# SurakshaRoute — AI-Powered Multimodal Safety Navigation for Women

SurakshaRoute is a safety-first multimodal navigation frontend built with React, Vite, React Router DOM, React-Leaflet, and Tailwind CSS. Rather than optimizing purely for the shortest travel time, SurakshaRoute surfaces **Estimated Safety Scores**, street-lighting coverage, transit hub proximity, and live journey monitoring controls across **Walking, Cab / Taxi, Bike / Scooter, Cycling, and Public Transport**.

## Key Pages

- **Landing Page (`/`)**: Safety-first overview, multimodal selector, how-it-works flow, clearly labeled sample Bengaluru metrics, and fictional demo testimonials.
- **Journey Planner (`/planner`)**: Two-panel layout with origin/destination inputs, swap locations, current demo location, transport mode selector, date/time & max extra time selector, and an interactive OpenStreetMap Leaflet map with filterable nearby safety facilities (police stations, hospitals, transit stops, and safe kiosks).
- **Route Comparison (`/routes`)**: Side-by-side comparison of fastest vs. safety-prioritized vs. balanced routes, transparent recommendation rationale, and map preview.
- **Live Journey Monitor (`/live`)**: Simulated live GPS marker progression along the selected route, speed/pause controls, simulated route deviation alert banner, Share Journey demo link, Report Issue modal, Trusted Contacts check-in, and an always-accessible Emergency SOS Demo confirmation dialog.
- **Profile & Settings (`/profile`)**: Edit profile, preferred transport mode, safety/notification/privacy toggles, and Trusted Contacts management saved to your account.
- **Journey History (`/history`)**: Filterable history of previous sample and session journeys with a detailed journey modal and one-click route re-planning.
- **Login & Registration (`/login`, `/register`)**: Real account sign-up and sign-in against the backend.

## Getting Started

### 1. Backend (FastAPI)

```bash
cd backend
python -m venv venv
venv\Scripts\activate            # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env              # then set SECRET_KEY (instructions inside the file)
uvicorn main:app --reload
```

The API starts on `http://localhost:8000` (interactive docs at `/docs` while `ENVIRONMENT=development`).
The SQLite database is created automatically. If you have an old `suraksha.db` from before this version,
delete it once (the schema gained columns and a new primary key on trusted contacts).

### 2. Frontend (React + Vite)

```bash
cp .env.example .env.local        # VITE_API_BASE_URL=http://localhost:8000
npm install
npm run dev
```

Leave `VITE_API_BASE_URL` empty to run the offline demo with sample data (no accounts).

### Tests

```bash
cd backend && pip install -r requirements-dev.txt && pytest
npm run lint && npm run build
```

## API

| Method | Path | Auth |
| --- | --- | --- |
| POST | `/api/auth/register`, `/api/auth/login` | no |
| POST | `/api/auth/refresh`, `/api/auth/logout`, `/api/auth/change-password` | yes |
| GET | `/api/auth/me` | yes |
| POST | `/api/routes/search` (real routes with an ORS key, demo otherwise) | yes |
| GET | `/api/places/search?q=` | yes |
| POST | `/api/contacts/{id}/verification`, `/api/contacts/{id}/verification/confirm` | yes |
| POST | `/api/journeys/{id}/location`, `/api/journeys/{id}/sos`, `/api/journeys/{id}/share` | yes |
| DELETE | `/api/journeys/{id}/share` | yes |
| GET | `/api/journeys/{id}/alerts` | yes |
| GET | `/api/track/{token}` (public, unguessable link) | no |
| POST | `/api/journeys/start`, `/api/journeys/complete` | yes |
| GET | `/api/journeys`, `/api/journeys/{id}` | yes |
| POST | `/api/journeys/{id}/report` | yes |
| GET / PUT | `/api/user/profile` | yes |
| DELETE | `/api/user/account` | yes |

## Real maps, tracking and SMS alerts

| Feature | How it works |
|---|---|
| Map markers and segments | Police stations, hospitals, pharmacies, bus stops and shops found within ~150 m of the route are drawn on the map. Each route is cut into up to 8 segments, each scored with the same rules and coloured green, amber or red on the map. A segment's data is matched by nearest point, so it is approximate. |
| Place suggestions | Typing 3+ letters in the planner shows suggestions from OpenRouteService. A picked suggestion sends its coordinates, so no second lookup is needed. |
| Routes and place search | The backend calls **OpenRouteService** (your key stays on the server). Without `ORS_API_KEY` the app shows clearly labelled demo routes. |
| Trusted-contact consent | A contact receives nothing until they confirm a 6-digit code texted to their own number. This stops the app being used to text strangers. |
| Start / arrival SMS | When you start a journey, verified contacts get an SMS with a private tracking link. They get an arrival SMS at the end. |
| Live tracking | The browser sends GPS fixes every ~10 s. The link opens `/track/<token>` (no sign-in) and shows the live position. The link dies when you stop sharing, 30 minutes after arrival, or after `SHARE_LINK_MAX_HOURS`. |
| Deviation alert | If 3 accurate fixes in a row are more than `DEVIATION_THRESHOLD_METERS` from the planned route, contacts are texted (at most once per 10 minutes). |
| SOS | Texts every verified contact with your location link. **It does not call the police.** The app tells the user to dial 112. |

Setup:

1. `ORS_API_KEY`: free key from openrouteservice.org.
2. SMS: create a Twilio account, then set `SMS_PROVIDER=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_FROM_NUMBER` (or `TWILIO_MESSAGING_SERVICE_SID`). **Sending SMS in India needs DLT registration of your sender ID and templates**; without it, carriers block messages. Twilio trial accounts can only text numbers you verified in Twilio.
3. Set `FRONTEND_BASE_URL` to your site's https address and make your host serve `index.html` for every path (single-page-app fallback), so `/track/...` links open.
4. Use HTTPS in production: browsers only give GPS access on secure pages.

**How the safety score is built** (shown to the user under "Why this score"):

- Start from the road types on the route (main roads up, isolated paths down).
- Check whether it is actually dark at that place and time (sun position, not a fixed hour).
- Look up OpenStreetMap around the route through the Overpass API: street lamps and roads tagged as lit (matters most after dark), police stations, hospitals and pharmacies (points up), bars and alcohol outlets, and abandoned or construction land (points down).
- Subtract points for issue reports other users filed near the route in the last 60 days.
- Missing map data never lowers a score. The card says "Lighting unknown" instead.

This is **not crime data**. There is no open, reliable crime feed to plug in, and OpenStreetMap is patchy in some areas. Set `SAFETY_DATA_ENABLED=false` to turn off the map-data lookup, or `OVERPASS_URL` to use your own Overpass server (the public one has fair-use limits).

**Background tracking:** a web page cannot run in the background. Before tracking starts the app asks permission (location, notifications) and keeps the screen awake while the page is open. If the phone locks, loses signal or the page is closed, the server texts your contacts after about 10 minutes without a location. Truly continuous tracking needs a native app.

Honest limits:

- The safety score is an **estimate** from road types and time of day. It is not real lighting, crime or CCTV data and is labelled that way in the app.
- Transit and scooter routes use driving directions as an approximation.
- A web page can only track while the phone is awake with the page open. Phones may pause background tabs. A native app would be more reliable.
- Rate limiting is in memory, so run one server process or move it to Redis before scaling out.
- Real SMS and OpenRouteService calls were tested here only against mocks. Test with your own keys before relying on them.

## Security

- Passwords hashed with Argon2id; strength policy enforced server side.
- JWT access tokens (30 min) with issuer/audience checks; refreshed automatically up to 12 h after sign-in.
- Logout and password change revoke every token for the user.
- Account lockout (5 failures, 15 min), per-IP and per-account rate limits, identical errors and timing for unknown emails.
- All input validated with Pydantic; every SQL query is parameterized; users can only access their own rows.
- Strict CORS and trusted-host lists, security headers, no-store caching on API responses, request size limit, no internal errors leaked.
- API docs are disabled when `ENVIRONMENT=production`.
- Frontend clears all stored personal data on sign-out, and the production build ships a Content-Security-Policy.

### Before deploying

- Serve everything over HTTPS (HSTS is sent automatically in production).
- Set `ENVIRONMENT=production`, `CORS_ORIGINS`, `ALLOWED_HOSTS` and a fresh `SECRET_KEY`.
- Also send `X-Frame-Options: DENY` / `frame-ancestors 'none'` from your frontend host.
- The rate limiter is in memory (single process). Use Redis if you run several workers.
- Set `TRUST_PROXY_HEADERS=true` only behind a proxy you control.
- Tokens live in `localStorage`; the CSP limits XSS risk. Moving to httpOnly cookies is a possible later step.

## Safety & Demo Notice

- Estimated Safety Scores and Bengaluru corridor conditions are **sample demonstration estimates**, not safety guarantees.
- Live GPS movement, route deviation warnings, and Emergency SOS triggers are **frontend simulations** and do not perform real GPS tracking or contact real emergency dispatch.

## Free deployment (Fly.io + Cloudflare Pages)

`backend/Dockerfile`, `backend/fly.toml` and `public/_redirects` are ready for this. See the step-by-step guide given with the project, or:

1. Backend: `cd backend && fly launch --no-deploy --copy-config`, `fly volumes create suraksha_data --size 1 --region bom`, `fly secrets set ...`, `fly scale count 1`, `fly deploy`.
2. Website: connect the repo to Cloudflare Pages (build `npm run build`, output `dist`, variable `VITE_API_BASE_URL`).
#   S u r a k s h a a  
 