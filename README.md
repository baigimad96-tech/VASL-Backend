# VASL Designer Lounge API

Django REST Framework API for the existing VASL Designer Lounge frontend.
MySQL is the default database; image uploads are stored as Django `ImageField`
files in `media/`.

## Setup (Windows)

Create a MySQL database, then from this `backend` directory run:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `MYSQL_DATABASE`, `MYSQL_USER`, and `MYSQL_PASSWORD` in `.env`, then run:

```powershell
python manage.py migrate
python manage.py import_db_json
python manage.py runserver
```

The API is available at `http://localhost:8000/api`. The importer reads the
frontend's `db.json` and copies its existing images from
`..\VASL-Designer-Lounge\public\images\vasl` into Django media storage.

## Endpoints

- `GET/POST/PUT/PATCH/DELETE /api/business`
- `GET/POST/PUT/PATCH/DELETE /api/branches` and `/api/branches/{id}`
- Full CRUD at `/api/slides`, `/api/categories`, and `/api/products`
- Authenticated `POST /api/enquiries`; owners and staff can read enquiry threads
- `POST /api/enquiries/{id}/messages` for owner follow-ups and staff replies;
  original enquiries cannot be edited or deleted
- Authenticated `GET /api/enquiries/unread-count` and
  `POST /api/enquiries/{id}/mark-read` for in-app notification badges
- Public `GET /api/reviews` returns approved reviews; authenticated users can
  submit reviews and view their own moderation status at `/api/reviews/mine`
- Staff can approve or reject review submissions; only approved reviews are
  public, and users cannot edit or delete submitted reviews
- `POST /api/auth/signup`, `/api/auth/login`, `/api/auth/refresh`,
  `/api/auth/logout`; authenticated `GET /api/auth/me`

Catalogue and business reads are public; catalogue writes require a staff
account and bearer access token. Submit image uploads as `multipart/form-data`
using the `image` field. Product responses expose the uploaded image under
`image`.

Enquiries require login so each conversation belongs to an account. Reviews
remain pending until staff approve or reject them. The React app polls unread
enquiry counts periodically and does not use FCM.

## Checks

```powershell
$env:DATABASE_ENGINE = "django.db.backends.sqlite3"
python manage.py test
```
