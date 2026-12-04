"""Inner Table. app with explicit local and HTTPS-proxied public modes."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import UUID
from usage import UsageLog
from planner import DEFAULT_SEARCH_MODEL, Planner, PlanError
from venue_research import VenueResearch
from accounts import Accounts, AccountError
from daily_limits import DailyRequestQuota, QuotaUnavailable
from shared_lists import allowed_url, fetch_shared_list, SharedListError

ROOT = Path(__file__).resolve().parent
PLACE_ID = re.compile(r"[A-Za-z0-9_-]{5,255}\Z")
PHOTO_NAME = re.compile(r"places/[A-Za-z0-9_-]{5,255}/photos/[A-Za-z0-9_-]{1,2000}\Z")
PLAN_ROUTES = {"/api/plan", "/api/plan/shortlist", "/api/account/plan", "/api/account/plan/shortlist"}
ACCOUNT_ENTRY = {
    ("GET", "/api/account/session"), ("GET", "/api/account/google/callback"),
    ("POST", "/api/account/google/start"), ("POST", "/api/account/sign-in"),
    ("POST", "/api/account/sign-up"), ("POST", "/api/account/sign-out"),
}
API_ROUTES = {
    "GET": {"/api/status", "/api/places/photo", "/api/account/session", "/api/account/guide",
            "/api/account/avatar", "/api/account/google/callback"},
    "POST": PLAN_ROUTES | {
        "/api/account/google/start", "/api/account/sign-in", "/api/account/sign-up",
        "/api/account/sign-out", "/api/account/guide", "/api/account/migrate",
        "/api/account/profile", "/api/account/connections", "/api/account/find-friend",
        "/api/account/follow", "/api/account/approve", "/api/account/revoke",
        "/api/account/unfollow", "/api/account/friend-guide", "/api/import/maps-list",
        "/api/places/search", "/api/places/details", "/api/places/research",
    },
}


def public_app_origin():
    mode = os.getenv('APP_MODE', 'local')
    if mode not in ('local', 'public'):
        raise ValueError('APP_MODE must be local or public.')
    if mode == 'local':
        return ''
    value = os.getenv('APP_PUBLIC_ORIGIN') or os.getenv('RENDER_EXTERNAL_URL', '')
    parsed = urlsplit(value)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.port or parsed.path not in ('', '/') or parsed.query or parsed.fragment
            or parsed.hostname in ('localhost', '127.0.0.1', '::1')):
        raise ValueError('Public mode requires the app HTTPS origin in APP_PUBLIC_ORIGIN or RENDER_EXTERNAL_URL.')
    return value.rstrip('/')


def load_env(path=ROOT / ".env"):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            key = key.strip()
            if re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
                os.environ.setdefault(key, value.strip().strip("\"'"))


class PlacesError(Exception):
    def __init__(self, message, status=400, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


PLACE_PHOTO_FIELDS = "id,photos"
PLACE_ENRICHMENT_FIELDS = (
    "id,displayName,formattedAddress,addressComponents,primaryType,primaryTypeDisplayName,"
    "types,photos,googleMapsUri,attributions"
)


class GooglePlaces:
    def __init__(self, key="", limit=40, reviews=False, usage=None):
        self.key = key
        self.limit = None if limit is None else max(1, min(int(limit), 1000))
        self.reviews = reviews
        self.used = 0
        self.lock = threading.Lock()
        self.usage = usage

    def status(self, *, unlimited=False):
        return {"configured": bool(self.key), "reviewsEnabled": self.reviews,
                "requestsUsed": self.used, "requestLimit": None if unlimited else self.limit}

    def request(self, resource, payload=None, fields=None, query=None, *, unlimited=False):
        if not self.key:
            raise PlacesError("Add GOOGLE_MAPS_API_KEY to your local .env and restart the server.", 503)
        if not unlimited:
            with self.lock:
                if self.limit is not None and self.used >= self.limit:
                    raise PlacesError("Local session request limit reached. Review Google Cloud usage before restarting.", 429)
                self.used += 1
        headers = {"X-Goog-Api-Key": self.key, "Content-Type": "application/json"}
        if fields:
            headers["X-Goog-FieldMask"] = fields
        url = "https://places.googleapis.com/v1/" + resource
        if query:
            url += "?" + urlencode(query)
        request = Request(url, data=json.dumps(payload).encode() if payload is not None else None, headers=headers)
        started = time.monotonic()
        http_status = 502
        try:
            with urlopen(request, timeout=15) as response:
                http_status = response.status
                return json.loads(response.read(2_000_000))
        except HTTPError as error:
            # Never forward upstream URLs, headers, or errors that could contain credentials.
            code = error.code
            http_status = code
            error.close()
            raise PlacesError({400: "Google rejected the request. Check that Places API (New) is enabled.",
                               403: "Google denied access. Check API restrictions, billing, and Places API (New).",
                               404: "This Google place or photo could not be found. Try matching again.",
                               429: "Google's quota was reached. Check your Cloud quota and billing."}.get(code, "Google Places is temporarily unavailable."),
                              code if code in [400, 403, 404, 429] else 502) from None
        except (URLError, TimeoutError, ValueError):
            raise PlacesError("Could not reach Google Places. Try again later.", 502) from None
        finally:
            if self.usage:
                operation = "search" if resource == "places:searchText" else "photo" if resource.endswith("/media") else "details"
                if operation == "search":
                    sku = "Text Search Pro"
                elif operation == "photo":
                    sku = "Place Photos"
                elif fields == PLACE_PHOTO_FIELDS:
                    sku = "Place Details Essentials IDs Only"
                elif fields == PLACE_ENRICHMENT_FIELDS:
                    sku = "Place Details Pro"
                else:
                    sku = "Place Details Enterprise + Atmosphere" if fields and "reviews" in fields else "Place Details Enterprise"
                self.usage.record(operation, http_status, round((time.monotonic() - started) * 1000), sku)

    @staticmethod
    def validate_search(name, neighborhood, include_photos):
        if not isinstance(name, str) or not name.strip() or len(name) > 200:
            raise PlacesError("Provide a place name up to 200 characters.")
        if not isinstance(neighborhood, str) or len(neighborhood) > 100:
            raise PlacesError("Invalid neighborhood.")
        if not isinstance(include_photos, bool):
            raise PlacesError("Invalid photo option.")

    def search(self, name, neighborhood="", include_photos=False, *, unlimited=False):
        self.validate_search(name, neighborhood, include_photos)
        fields = "places.id,places.displayName,places.formattedAddress,places.googleMapsUri,places.attributions"
        if include_photos:
            fields += ",places.photos"
        data = self.request("places:searchText", {
            "textQuery": " ".join(part for part in [name.strip(), neighborhood.strip()] if part),
            "pageSize": 3, "languageCode": "en", "regionCode": "US",
            "locationBias": {"circle": {"center": {"latitude": 40.7306, "longitude": -73.9866}, "radius": 30000}}
        }, fields, unlimited=unlimited)
        places = data.get("places", [])[:3]
        if include_photos:
            for place in places:
                place["photos"] = (place.get("photos") or [])[:1]
        return {"places": places}

    def validate_details(self, place_id, include_reviews, photos_only, enrichment_only):
        if not isinstance(place_id, str) or not PLACE_ID.fullmatch(place_id):
            raise PlacesError("Invalid Google place ID.")
        if not isinstance(include_reviews, bool):
            raise PlacesError("Invalid review option.")
        if not isinstance(photos_only, bool) or not isinstance(enrichment_only, bool):
            raise PlacesError("Invalid place details option.")
        if sum((include_reviews, photos_only, enrichment_only)) > 1:
            raise PlacesError("Choose one place details option.")
        if include_reviews and not self.reviews:
            raise PlacesError("Reviews are disabled locally. Set GOOGLE_PLACES_REVIEWS_ENABLED=true to enable the higher-priced review tier.")

    def details(self, place_id, include_reviews=False, photos_only=False, enrichment_only=False, *, unlimited=False):
        self.validate_details(place_id, include_reviews, photos_only, enrichment_only)
        fields = PLACE_PHOTO_FIELDS if photos_only else PLACE_ENRICHMENT_FIELDS
        if not photos_only and not enrichment_only:
            fields += ",priceRange,websiteUri"
        if include_reviews:
            fields += ",reviews,editorialSummary,servesLunch,servesDinner,goodForGroups,liveMusic"
        data = self.request("places/" + quote(place_id, safe=""), fields=fields, unlimited=unlimited)
        # Only one photo is needed per card. Review order remains Google's relevance order.
        data["photos"] = data.get("photos", [])[:1]
        if not photos_only:
            data["reviews"] = data.get("reviews", [])[:5] if include_reviews else []
        return data

    @staticmethod
    def validate_photo(name):
        if not isinstance(name, str) or not PHOTO_NAME.fullmatch(name):
            raise PlacesError("Invalid photo resource.")

    def photo(self, name, *, unlimited=False):
        self.validate_photo(name)
        data = self.request(name + "/media", query={"maxWidthPx": 800, "skipHttpRedirect": "true"}, unlimited=unlimited)
        uri = data.get("photoUri", "")
        parsed = urlsplit(uri)
        if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port or not (
                (parsed.hostname or "").endswith(".googleusercontent.com") or
                (parsed.hostname or "").endswith(".ggpht.com")):
            raise PlacesError("Google returned an unsupported photo URL.", 502)
        try:
            # Do not send the API credential to the photo host. Redirects are not followed.
            from urllib.request import HTTPRedirectHandler, build_opener
            class NoRedirect(HTTPRedirectHandler):
                def redirect_request(self, *args, **kwargs):
                    return None
            with build_opener(NoRedirect()).open(Request(uri), timeout=15) as response:
                mime = response.headers.get_content_type()
                content = response.read(8_000_001)
                if mime not in ["image/jpeg", "image/png", "image/webp"] or len(content) > 8_000_000:
                    raise PlacesError("Unsupported photo response.", 502)
                return content, mime
        except (HTTPError, URLError, TimeoutError):
            raise PlacesError("Photo unavailable. Match again to get a fresh reference.", 502) from None


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "docs"), **kwargs)

    def translate_path(self, path):
        route = urlsplit(path).path
        if getattr(self.server, 'public_origin', ''):
            if route == '/':
                return super().translate_path('/prototype/index.html')
            if re.fullmatch(r'/[a-z0-9-]+\.(?:css|js)|/artwork/[a-zA-Z0-9_.-]+', route):
                app_asset = super().translate_path('/prototype' + route)
                if Path(app_asset).is_file():
                    return app_asset
        return super().translate_path(path)

    def setup(self):
        super().setup()
        if getattr(self.server, 'public_origin', ''):
            self.connection.settimeout(30)

    def log_message(self, format, *args):
        if getattr(self.server, 'public_origin', ''):
            print(format % args, flush=True)
        else:
            super().log_message(format, *args)

    def log_request(self, code="-", size="-"):
        # Request counters belong in the private ledger, with photo references omitted.
        self.log_message("%s %s %s", self.command, urlsplit(self.path).path, code)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer" if urlsplit(self.path).path == '/api/account/google/callback' else "strict-origin-when-cross-origin")
        if getattr(self.server, 'public_origin', ''):
            self.send_header('Strict-Transport-Security', 'max-age=31536000')
        super().end_headers()

    def validate_request(self, route):
        oauth_callback = route == '/api/account/google/callback'
        host = self.headers.get("Host", "")
        public_origin = getattr(self.server, 'public_origin', '')
        expected_origin = public_origin or 'http://' + host
        allowed = [urlsplit(public_origin).netloc] if public_origin else [f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"]
        origin = self.headers.get("Origin")
        if host not in allowed or (origin and origin != expected_origin) or (not oauth_callback and self.headers.get("Sec-Fetch-Site") == "cross-site"):
            raise PlacesError("Open Inner Table. at its app address to make this request.", 403)
        if public_origin and self.command == 'POST' and origin != public_origin:
            raise PlacesError('This request needs to come from the app.', 403)
        if route not in API_ROUTES[self.command]:
            raise PlacesError('Not found.', 404)
        accounts = getattr(self.server, 'accounts', None)
        session = accounts.get_session(self.headers.get('Cookie'))[1] if accounts else None
        if (public_origin and route.startswith('/api/account/') and not session
                and (self.command, route) not in ACCOUNT_ENTRY):
            raise AccountError('Please sign in to use your account guide.', 401)
        return session

    def quota_visitor(self):
        # The documented Cloudflare header is trusted only for this Render public edge.
        forwarded = self.headers.get_all('CF-Connecting-IP', [])
        if getattr(self.server, 'render_public_edge', False) and len(forwarded) == 1:
            address = forwarded[0].strip()
            if '%' not in address:
                try:
                    return str(ipaddress.ip_address(address))
                except ValueError:
                    pass
        return self.client_address[0]

    def charge_request(self, route, session):
        public_origin = getattr(self.server, 'public_origin', '')
        owner_id = getattr(self.server, 'demo_owner_id', None)
        owner = bool(owner_id and session and session['user']['id'] == owner_id)
        if public_origin and route != '/api/account/google/callback':
            endpoint = (self.command, route)
            if endpoint == ('POST', '/api/account/sign-out') or (not session and endpoint in {
                ('GET', '/api/account/session'),
                ('POST', '/api/account/sign-in'),
                ('POST', '/api/account/google/start'),
            }):
                # Keep account switching reachable under the auth system's own controls.
                return False
            priority = route.startswith('/api/account/') or route in ('/api/plan', '/api/plan/shortlist')
            try:
                retry_after = self.server.api_limiter.consume(self.quota_visitor(), priority=priority, owner=owner)
            except QuotaUnavailable:
                raise PlacesError('The demo allowance is temporarily unavailable. Please try again.', 503) from None
            if retry_after:
                message = ('Today’s demo allowance is used.' if priority else 'Today’s background allowance is used.')
                raise PlacesError(message + ' Try again after midnight New York time.', 429, retry_after)
        return owner

    def read_request_json(self, route):
        if len(self.headers.get_all("Content-Type", [])) != 1 or self.headers.get_content_type() != "application/json":
            raise PlacesError("Send JSON.", 415)
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]+", lengths[0]) or self.headers.get("Transfer-Encoding"):
            raise PlacesError("Invalid JSON or request length.")
        maximum = (20_000_000 if route in ('/api/account/guide', '/api/account/migrate')
                   else 1_000_000 if route in PLAN_ROUTES
                   else 124_000 if route == '/api/account/profile' else 8192)
        length = int(lengths[0])
        if not 0 < length <= maximum:
            raise PlacesError("Request too large or empty.", 413)
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise PlacesError("Invalid JSON or request length.")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise PlacesError("Send a JSON object.")
        return data

    def json_response(self, data, status=200, cookie=None, retry_after=None):
        content = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        if retry_after is not None:
            self.send_header("Retry-After", str(retry_after))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        route = urlsplit(self.path)
        if route.path == '/healthz':
            self.json_response({'ok': True})
            return
        if not route.path.startswith("/api/"):
            # Static files come exclusively from docs, never the repo root or .env.
            if any(part.startswith(".") for part in route.path.split("/") if part):
                self.send_error(404)
                return
            return super().do_GET()
        try:
            session = self.validate_request(route.path)
            if route.path == '/api/places/photo':
                photo_name = parse_qs(route.query).get("name", [""])[0]
                GooglePlaces.validate_photo(photo_name)
            owner_request = self.charge_request(route.path, session)
            if route.path == '/api/account/google/callback':
                try:
                    _, cookie = self.server.accounts.finish_google(parse_qs(route.query).get('code', [''])[0], self.headers.get('Cookie'))
                    sign_in = 'google'
                except AccountError:
                    cookie = None
                    sign_in = 'failed'
                self.send_response(303)
                entry = '/' if getattr(self.server, 'public_origin', '') else '/prototype/'
                self.send_header('Location', f'{entry}?signin={sign_in}')
                if cookie:
                    self.send_header('Set-Cookie', cookie)
                secure = '; Secure' if getattr(self.server, 'public_origin', '') else ''
                self.send_header('Set-Cookie', 'inner_table_google=; HttpOnly; SameSite=Lax; Path=/api/account/google; Max-Age=0' + secure)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            if route.path == '/api/account/avatar':
                owner = parse_qs(route.query).get('owner', [''])[0]
                content = self.server.accounts.profile_photo(owner, self.headers.get('Cookie'))
                self.send_response(200)
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Content-Length', str(len(content)))
                self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
                self.end_headers()
                self.wfile.write(content)
            elif route.path.startswith('/api/account/'):
                result, cookie = self.server.accounts.handle('GET', route.path, {}, self.headers.get('Cookie'))
                self.json_response(result, cookie=cookie)
            elif route.path == "/api/status":
                self.json_response({
                    **self.server.places.status(unlimited=owner_request),
                    "aiConfigured": bool(getattr(getattr(self.server, "planner", None), "key", "")),
                    "venueResearchConfigured": bool(getattr(getattr(self.server, "venue_research", None), "key", "")),
                })
            elif route.path == "/api/places/photo":
                content, mime = self.server.places.photo(photo_name, unlimited=owner_request)
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            else:
                raise PlacesError("Not found.", 404)
        except (PlacesError, AccountError) as error:
            self.json_response({"error": str(error)}, error.status, retry_after=getattr(error, 'retry_after', None))

    def do_POST(self):
        try:
            session = self.validate_request(self.path)
            data = self.read_request_json(self.path)
            if self.path in PLAN_ROUTES:
                Planner.validate_input(data)
            if self.path == '/api/import/maps-list':
                maps_url = data.get('url')
                if not isinstance(maps_url, str) or len(maps_url) > 4000 or not allowed_url(maps_url.strip()):
                    raise PlacesError('Paste an HTTPS Google Maps list link.')
            if self.path == '/api/places/research':
                VenueResearch.validate_input(data)
            if self.path == '/api/places/search':
                search_input = (data.get("name"), data.get("neighborhood", ""), data.get("includePhotos", False))
                GooglePlaces.validate_search(*search_input)
            if self.path == '/api/places/details':
                details_input = (data.get("placeId"), data.get("includeReviews", False),
                                 data.get("photosOnly", False), data.get("enrichmentOnly", False))
                self.server.places.validate_details(*details_input)
            owner_request = self.charge_request(self.path, session)
            if self.path == '/api/account/google/start':
                origin = getattr(self.server, 'public_origin', '') or 'http://' + self.headers['Host']
                result, cookie = self.server.accounts.start_google(origin)
                self.json_response(result, cookie=cookie)
                return
            if self.path == '/api/import/maps-list':
                try:
                    self.json_response(fetch_shared_list(data.get('url')))
                except SharedListError as error:
                    self.json_response({'error': str(error)}, 400)
                return
            if self.path in ('/api/account/plan', '/api/account/plan/shortlist'):
                verified = self.server.accounts.prepare_friend_plan(data, self.headers.get('Cookie'))
                self.json_response(self.server.planner.recommend(verified, shortlist=self.path.endswith('/shortlist'), unlimited=owner_request))
                return
            elif self.path == '/api/account/friend-guide':
                self.json_response(self.server.accounts.followed_guide(data.get('ownerId'), self.headers.get('Cookie')))
                return
            elif self.path.startswith('/api/account/'):
                result, cookie = self.server.accounts.handle('POST', self.path, data, self.headers.get('Cookie'))
                self.json_response(result, cookie=cookie)
                return
            elif self.path in ("/api/plan", "/api/plan/shortlist"):
                self.json_response(self.server.planner.recommend(data, shortlist=self.path.endswith("/shortlist"), unlimited=owner_request))
                return
            elif self.path == "/api/places/research":
                self.json_response(self.server.venue_research.check(data, unlimited=owner_request))
                return
            elif self.path == "/api/places/search":
                result = self.server.places.search(*search_input, unlimited=owner_request)
            elif self.path == "/api/places/details":
                result = self.server.places.details(*details_input, unlimited=owner_request)
            else:
                raise PlacesError("Not found.", 404)
            self.json_response({"result": result, "usage": self.server.places.status(unlimited=owner_request)})
        except (ValueError, json.JSONDecodeError):
            self.json_response({"error": "Invalid JSON or request length."}, 400)
        except (PlacesError, PlanError, AccountError) as error:
            self.json_response({"error": str(error)}, error.status, retry_after=getattr(error, 'retry_after', None))


def main():
    load_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=int(os.getenv('PORT', '8001')))
    parser.add_argument("--no-places-limit", action="store_true",
                        help="Remove the app's Google Places request cap in loopback mode.")
    args = parser.parse_args()
    try:
        origin = public_app_origin()
    except ValueError as error:
        parser.error(str(error))
    if origin and args.no_places_limit:
        parser.error("--no-places-limit is available only in the local preview.")
    places_limit = None if args.no_places_limit else os.getenv("GOOGLE_PLACES_MAX_REQUESTS_PER_SESSION", "40")
    accounts = Accounts(os.getenv('SUPABASE_URL', ''), os.getenv('SUPABASE_PUBLISHABLE_KEY', ''), origin)
    owner_id = os.getenv('DEMO_OWNER_ACCOUNT_ID', '')
    if owner_id:
        try:
            owner_id = str(UUID(owner_id))
        except ValueError:
            parser.error("DEMO_OWNER_ACCOUNT_ID must be a Supabase user UUID.")
    api_limiter = None
    if origin:
        if not accounts.configured:
            parser.error("Public mode needs a Supabase project for daily usage.")
        try:
            api_limiter = DailyRequestQuota(accounts.request, os.getenv('DEMO_QUOTA_SECRET', ''))
        except ValueError as error:
            parser.error(str(error))
    server = ThreadingHTTPServer(('0.0.0.0' if origin else '127.0.0.1', args.port), Handler)
    server.public_origin = origin
    server.render_public_edge = bool(origin and os.getenv('RENDER') == 'true' and os.getenv('RENDER_EXTERNAL_URL'))
    server.api_limiter = api_limiter
    server.demo_owner_id = owner_id
    server.accounts = accounts
    server.planner = Planner(os.getenv("OPENROUTER_API_KEY", ""), os.getenv("OPENROUTER_MODEL", DEFAULT_SEARCH_MODEL),
                             UsageLog(ROOT / ".local" / "usage.jsonl"))
    research_key = server.planner.key if os.getenv("VENUE_RESEARCH_ENABLED", "false").lower() == "true" else ""
    server.venue_research = VenueResearch(research_key, "openai/gpt-4o-mini", server.planner.usage)
    server.places = GooglePlaces(os.getenv("GOOGLE_MAPS_API_KEY", ""),
                                 places_limit,
                                 os.getenv("GOOGLE_PLACES_REVIEWS_ENABLED", "false").lower() == "true",
                                 UsageLog(ROOT / ".local" / "usage.jsonl"))
    print('Inner Table. app: ' + (origin + '/' if origin else f'http://127.0.0.1:{args.port}/prototype/'), flush=True)
    print("Google key configured: " + ("yes" if server.places.key else "no") + "; key values are never printed.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
