# Remmy's Glam Cosmetics — Django store

A multi-page skincare store with customer accounts, a WhatsApp-friendly checkout,
and a staff dashboard where the business owner manages products, ingredients,
size/price/stock options, categories, and orders.

## What's inside

| Area | URL | Who |
|---|---|---|
| Landing page (full-screen video, "What should you get?" for each skin type) | `/` | Everyone |
| Shop home, all products, product pages, about, contact | `/home/`, `/shop/`, `/product/<slug>/`, `/about/`, `/contact/` | Everyone |
| Bag & checkout | `/bag/`, `/checkout/` | Everyone (guest checkout allowed) |
| Sign up / log in / my orders | `/accounts/signup/`, `/accounts/login/`, `/accounts/profile/` | Customers |
| Forgot password / change password | `/accounts/password/reset/`, `/accounts/password/change/` | Customers |
| **Store dashboard** (products, photos, ingredients, options, categories, orders, customers & staff) | `/dashboard/` | Staff only |
| Django's built-in admin (advanced) | `/django-admin/` | Superusers |

**Landing page.** The front page (`/`) plays a muted, looping video behind the headline, then
suggests a routine for each skin type: one product per category, preferring in-stock
bestsellers, so it updates itself as the catalogue changes. Phones get a small (1.3 MB) video,
larger screens a 720p one. Visitors who ask their device for reduced motion or data saving see
a still image instead, and everyone gets a pause button. To use your own video, replace
`static/video/landing-720.mp4` (about 1280×720), `landing-360.mp4` (about 640×360) and the still
`landing-poster.jpg`, keeping the same names. Short (10–20 s), silent and without on-screen text
works best. The current clip is a stand-in from Mixkit (free licence, commercial use allowed).

Logging out always lands on the login page.

**Checkout flow:** the customer fills in delivery details → an order is saved (visible in
the dashboard) → they get a button that opens WhatsApp with the full order pre-written.
Delivery fee and payment are confirmed on WhatsApp.

Products without a price show **“Price on request”** and an *Ask on WhatsApp* button instead
of *Add to bag*.

## Run it locally

Needs Python 3.10+.

```bash
git clone https://github.com/iamanexcellentchild-web/RemmysGlam.git
cd RemmysGlam
python -m venv venv
# Windows: venv\Scripts\activate     macOS/Linux: source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env                 # then put a secret key in it (command inside the file)
                                     # and uncomment DJANGO_HTTPS=0 for http://127.0.0.1
python manage.py migrate
python manage.py seed_store          # loads all 44 products + the 12 product photos
python manage.py createsuperuser     # this is the business owner's login
python manage.py collectstatic --noinput
python manage.py runserver
```

Open http://127.0.0.1:8000 for the shop and http://127.0.0.1:8000/dashboard/ for the dashboard
(log in with the superuser you just created).

### Debug mode and error pages
`DEBUG` is **off by default** everywhere, so visitors see the store's own *Page not found*,
*Something went wrong* and *Page expired* pages, never code or settings. Crashes are still
recorded, with the full traceback, in the server log (the terminal locally, the **Logs**
tab on Render).

With DEBUG off, CSS/JS is served from `staticfiles/`, so re-run `collectstatic` after
editing anything in `static/`. While developing on your own computer you may set
`DJANGO_DEBUG=1` in `.env` for detailed error pages and live CSS. **Never set it on Render.**

### Tests
```bash
python manage.py test
```
This includes a check that every model change has a migration. Run
`python manage.py makemigrations` whenever you change `models.py`, and commit the new
file in `*/migrations/`. A missing migration is what crashed `/accounts/profile/`
with `OperationalError`.

## Customer accounts

- Customers log in with their **username or email**. After 5 wrong passwords in a row,
  that login is paused for 15 minutes (choosing a new password lifts the pause).
- **Forgot password?** sends a reset link by email (set up `EMAIL_*` below). Until email is
  set up, the message is printed to the server log, not sent. Staff can always create a
  reset link from the dashboard instead and send it on WhatsApp (see below).
- Logged-in customers can change their password from **My account**.

## Store dashboard (`/dashboard/`)

Staff accounts land here after logging in. While logged in as staff, the shop itself also
shows admin tools that customers never see:
- a dark **Admin bar** at the top of every page (Dashboard, Add product, Products, Categories,
  Orders with a count of pending ones)
- a **pencil button** on every product card
- on a product page: **Edit, Mark sold out / in stock, Remove or add photo, Delete**
- on a category page: **Add product to this category** and **Edit category**

**Products.** Add, edit and delete products, with ingredients, extra size/price options and a
photo (JPG/PNG/WebP up to 5 MB, with a live preview). Replacing or removing a photo, or
deleting a product, also deletes the old file from storage, so Cloudinary doesn't fill
up with unused images. In the product list, tick several products to **mark them in stock,
sold out, or delete** them together (deleting always asks you to confirm first).

**Orders.** Change an order's status, message the customer on WhatsApp, or delete test and
duplicate orders. For real orders, prefer the **Cancelled** status so your records stay complete.

**Customers & staff.** Search all accounts and see each one's orders. For a customer you can:
- **Create a password reset link** to send them on WhatsApp (it works once and expires in 3 days)
- **Disable login** (and enable it again)
- **Delete the account** (their past orders are kept as guest orders)

Only the owner (a superuser) can **give or remove dashboard access** for staff. Nobody can
change their own account or the owner's from here, so the owner can't be locked out by accident.
For anything else, superusers have **Advanced admin** (`/django-admin/`).

### Giving someone dashboard access
Let them sign up on the website, then (as the owner) open **Customers & staff → their name →
Give dashboard access**.

In the product editor, the main size and price are the default option. Add additional
sizes/formats under **Purchase options**; each one has its own price and stock status.
List ingredients as separate entries, with optional customer-facing notes.

## Settings to change before going live

Locally these go in `.env` (see `.env.example`); on Render, under **Environment**.
A blank value counts as "not set".

| Variable | What it is |
|---|---|
| `DJANGO_SECRET_KEY` | A long random string. **Required**: the site refuses to start without it (unless DEBUG is on) |
| `DJANGO_DEBUG` | Off unless set to `1`. Leave unset or `0` in production |
| `DJANGO_ALLOWED_HOSTS` | e.g. `remmysglam.com,www.remmysglam.com` (the `*.onrender.com` name is added automatically) |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | e.g. `https://remmysglam.com,https://www.remmysglam.com` |
| `DJANGO_HTTPS` | HTTPS redirect + secure cookies. On whenever DEBUG is off; set `0` only on your own computer |
| `DJANGO_HSTS_SECONDS` | Defaults to `3600`. Raise to `31536000` once the domain is settled on HTTPS |
| `DATABASE_URL` | PostgreSQL connection URL from Neon (unset = local SQLite) |
| `CLOUDINARY_URL` | Cloudinary URL from the Cloudinary dashboard (keep it secret; unset = `media/` folder) |
| `STORE_WHATSAPP` | WhatsApp number, digits only, international format. Defaults to `2348133030700` |
| `STORE_PHONE_DISPLAY` | How the number is shown on the site. Defaults to `+234 813 303 0700` |
| `STORE_EMAIL` | Defaults to remilekunogwu2018@gmail.com |
| `STORE_INSTAGRAM`, `STORE_TIKTOK`, `STORE_FACEBOOK` | Full profile URLs (leave Facebook empty to hide it) |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Outgoing email for password-reset links. For Gmail use `smtp.gmail.com`, port `587`, and a Google **App Password** (needs 2-Step Verification), never your normal password. Unset = emails go to the server log |
| `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL`, `DJANGO_SUPERUSER_PASSWORD` | Deploy only: the owner account `build.sh` creates if it doesn't exist yet (see below) |
| `SEED_STORE` | Deploy only: set `0` to stop the first deploy loading the starter catalogue |

## Deploying on Render with Neon and Cloudinary

This is one server-rendered Django site (shop, accounts, checkout and dashboard together),
so it is deployed as a single Render **web service**. Everything Render needs is in the
repository: `render.yaml` (the Blueprint) and `build.sh` (runs on every deploy).

**1. Neon (database).** Create a free project at neon.tech, region **AWS Europe Central 1
(Frankfurt)** to match Render. On the dashboard, click **Connect** and copy the connection
string (the *pooled* one is fine). It starts with `postgresql://`.

**2. Cloudinary (product photos).** Create a free account at cloudinary.com. On the dashboard,
copy the **API environment variable**, the part starting with `cloudinary://`. Render's disk is
wiped on every deploy, so uploaded photos must live here.

**3. Render.** Sign in with GitHub, then **New + → Blueprint** and pick this repository.
Render reads `render.yaml` and asks for these values once:

| Prompt | Value |
|---|---|
| `DATABASE_URL` | The Neon connection string |
| `CLOUDINARY_URL` | The `cloudinary://...` value |
| `DJANGO_SUPERUSER_USERNAME` | The owner's login name, e.g. `remmy` |
| `DJANGO_SUPERUSER_EMAIL` | The owner's email (used by *Forgot password?*) |
| `DJANGO_SUPERUSER_PASSWORD` | A strong password (8+ characters, not all numbers) |

`DJANGO_SECRET_KEY` is generated by Render, and `DEBUG` is off. Click **Apply**.

The first deploy takes a few minutes. `build.sh` installs packages, collects CSS/JS, creates
the database tables, creates the owner account, and loads the starter catalogue (44 products,
with the 12 photos uploaded to Cloudinary). The site is then live at
`https://remmys-glam.onrender.com` (or a similar name Render shows you). Log in at
`/accounts/login/` to reach the dashboard.

Later deploys never change the owner account (a password changed on the website stays
changed) and never re-add the starter catalogue once the shop has any products or categories.
After the first deploy you may delete `DJANGO_SUPERUSER_PASSWORD` from **Environment**.

**Updating the site:** push to the `main` branch on GitHub and Render redeploys automatically.
If a deploy fails (see the **Events** and **Logs** tabs), the previous version keeps running.

### Free plan limits
- The site **sleeps after 15 minutes** without visitors; the next visit takes about a minute to
  wake it. For a shop, upgrade to the **Starter** plan (always on) under *Settings → Instance type*.
- **No Shell**: that is why the owner account and catalogue are created by `build.sh`.
- **No outgoing email** (SMTP is blocked), so *Forgot password?* emails only appear in the
  logs. Reset customers' passwords with **Customers & staff → Create a password reset link**
  and send it on WhatsApp, or add `EMAIL_*` settings once on a paid plan.
- Neon's free database also sleeps when idle; the first page after a quiet period is slower.

### Your own domain
In Render, open *Settings → Custom Domains*, add `remmysglam.com` and `www.remmysglam.com`, and
copy the DNS records Render shows into your domain registrar's DNS panel. Then add, under
**Environment**:
- `DJANGO_ALLOWED_HOSTS` = `remmysglam.com,www.remmysglam.com`
- `DJANGO_CSRF_TRUSTED_ORIGINS` = `https://remmysglam.com,https://www.remmysglam.com`

Once the domain works on HTTPS, set `DJANGO_HSTS_SECONDS` to `31536000`.

## Project layout

```
remmysglam/   settings, root URLs, shared test helpers (testing.py)
shop/         products, ingredients, options, categories, orders, bag, checkout
accounts/     sign up, log in/out, profile & order history
dashboard/    staff-only product / category / order management
templates/    all HTML (base.html, shop/, accounts/, dashboard/, partials/,
              404/403 pages, and self-contained 400/500/403_csrf pages in errors/)
static/       css/style.css, js/main.js
```

## Catalogue notes (from the owner's price list — please confirm)

- **Whipped Body Soap:** the chat lists 250g at ₦12,000 *and* ₦20,000, plus a ₦43,000 entry. Seeded as
  250g = ₦20,000 and the 500ml jar (from the photo) = ₦43,000.
- **Activated Charcoal Scrub:** listed at ₦9,000 and later ₦10,000 → seeded at ₦10,000.
- No price yet (shown as “Price on request”): Natural Face Sunscreen, Natural Sunscreen, Luxe Body Lotion,
  Milk-Based Body Wash, Shimmering Body Oil (Sunrise Glow).
- “National scrub / wash” → **Natural**; “Morocco soap” → **Moroccan Soap**; “Activeded chorcol” → **Activated Charcoal**.
- Product descriptions are general starter copy — the owner can edit them and manage ingredients/options from the dashboard.
- Photos are included for 12 products; the rest show a branded placeholder until a photo is uploaded.
