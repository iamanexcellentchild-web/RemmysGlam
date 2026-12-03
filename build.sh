#!/usr/bin/env bash
# Render runs this on every deploy (see render.yaml). It stops at the first failing
# step, and then the previous version of the site keeps running.
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --noinput   # CSS/JS for WhiteNoise
python manage.py migrate --noinput         # apply database changes
python manage.py ensure_owner              # first deploy only: create the owner login

# First deploy only: load the starter catalogue (photos upload to Cloudinary).
# Does nothing once the shop has any products or categories. Set SEED_STORE=0 to skip.
if [ "${SEED_STORE:-1}" != "0" ]; then
  python manage.py seed_store --if-empty
fi
