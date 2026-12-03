"""
Load the Remmy's Glam catalogue (from the owner's price list) with product photos.

    python manage.py seed_store             # add anything that is missing
    python manage.py seed_store --if-empty  # only on a brand-new shop (used by build.sh on deploy)
    python manage.py seed_store --reset     # wipe products & categories first (orders are kept)
"""
from decimal import Decimal
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction

from shop.models import Category, Product

SEED_DIR = Path(__file__).resolve().parents[2] / "seed_images"
SKINS = ["oily", "dry", "combination", "normal"]
SKIN_WORDS = {"oily": "oily", "dry": "dry", "combination": "combination", "normal": "normal"}

CATEGORIES = [
    ("Face Serums", "fa-eye-dropper", "Concentrated serums, matched to your skin type."),
    ("Moisturizers", "fa-pump-medical", "Daily face moisturizers in an airless pump."),
    ("Toners", "fa-spray-can-sparkles", "Mist-on toners to prep skin after cleansing."),
    ("Face Washes", "fa-pump-soap", "Everyday and acne-focused cleansers."),
    ("Sunscreens", "fa-sun", "Daily sun care for face and body."),
    ("Body Butters & Lotions", "fa-jar", "Rich body butters and lotion for soft, glowing skin."),
    ("Body Scrubs", "fa-hand-sparkles", "Exfoliating scrubs for smoother-feeling skin."),
    ("Body Washes", "fa-bath", "Shower washes for every day."),
    ("Soaps", "fa-soap", "Whipped, black and Moroccan soaps."),
    ("Body Oils", "fa-droplet", "Shimmering and nourishing body oils."),
]

SERUM_USE = "After cleansing and toning, apply 2–3 drops to your face and pat in gently. Follow with your moisturizer."
MOIST_USE = "Pump a small amount onto your fingertips and massage into clean skin, morning and night."
TONER_USE = ("After cleansing your face, spray the toner directly onto your skin, or onto a cotton pad "
             "and wipe it gently over your face. Follow with serum and moisturizer.")
WASH_USE = "Massage a small amount onto damp skin, lather gently for 30–60 seconds, then rinse with lukewarm water."


def P(category, name, size, price, skin="all", short="", description="", how_to_use="", image=None, **flags):
    return dict(
        category=category, name=name, size=size, skin_type=skin,
        price=Decimal(price) if price is not None else None,
        short_description=short, description=description, how_to_use=how_to_use, image=image, **flags,
    )


def build_products():
    items = []
    serum_imgs = {"oily": "acne-serum-oily.jpg", "dry": "acne-serum-dry.jpg", "combination": "acne-serum-combination.jpg"}
    for s in SKINS:
        w = SKIN_WORDS[s]
        items.append(P(
            "Face Serums", "Acne Face Serum", "30ml", 10000, s,
            short=f"Targeted serum for blemish-prone {w} skin.",
            description=f"A lightweight serum made for blemish-prone {w} skin. Use it daily as the treatment step of your routine for clearer-looking, balanced skin.",
            how_to_use=SERUM_USE, image=serum_imgs.get(s),
            is_bestseller=s in ("combination", "oily"), is_featured=s in ("oily", "combination"),
        ))
    for s in SKINS:
        w = SKIN_WORDS[s]
        items.append(P(
            "Face Serums", "Face Serum", "30ml", 10000, s,
            short=f"Everyday glow serum for {w} skin.",
            description=f"A daily face serum formulated for {w} skin, to keep your complexion smooth, even and radiant.",
            how_to_use=SERUM_USE,
        ))
    items.append(P("Face Serums", "Hyaluronic Acid Serum", "30ml", 10000,
                   short="Hydrating serum for all skin types.",
                   description="A hydration-boosting serum that helps skin feel plump, soft and comfortable. Suitable for all skin types.",
                   how_to_use=SERUM_USE))
    items.append(P("Face Serums", "Gel-Based Serum", "30ml", 10000,
                   short="Light, fast-absorbing gel serum.",
                   description="A lightweight gel texture that sinks in quickly without feeling heavy — ideal under moisturizer and sunscreen.",
                   how_to_use=SERUM_USE))

    moist_imgs = {"oily": "moisturizer-oily.jpg", "dry": "moisturizer-dry.jpg", "combination": "moisturizer-combination.jpg"}
    for s in ["combination", "oily", "dry", "normal"]:
        w = SKIN_WORDS[s]
        items.append(P(
            "Moisturizers", "Face Moisturizer", "50ml", 15000, s,
            short=f"Daily moisture made for {w} skin.",
            description=f"A face moisturizer balanced for {w} skin, in a hygienic 50ml pump bottle. Keeps skin soft and hydrated through the day.",
            how_to_use=MOIST_USE, image=moist_imgs.get(s),
            is_bestseller=s == "combination", is_featured=s in ("combination", "dry"),
        ))

    toner_imgs = {"oily": "toner-oily.jpg", "dry": "toner-dry.jpg", "combination": "toner-combination.jpg"}
    for s in SKINS:
        w = SKIN_WORDS[s]
        items.append(P(
            "Toners", "Face Toner", "100ml", 12000, s,
            short=f"Refreshing mist toner for {w} skin.",
            description=f"A refreshing spray toner for {w} skin. Use it after cleansing to remove leftover residue and prep skin for serum.",
            how_to_use=TONER_USE, image=toner_imgs.get(s), is_featured=s == "oily",
        ))

    for s in SKINS:
        w = SKIN_WORDS[s]
        items.append(P(
            "Face Washes", "Acne Face Wash", "100ml", 15000, s,
            short=f"Clarifying cleanser for blemish-prone {w} skin.",
            description=f"A clarifying face wash for blemish-prone {w} skin. Cleanses away oil, dirt and sweat without stripping.",
            how_to_use=WASH_USE,
        ))
    for s in SKINS:
        w = SKIN_WORDS[s]
        items.append(P(
            "Face Washes", "Face Wash", "100ml", 13000, s,
            short=f"Gentle daily cleanser for {w} skin.",
            description=f"A gentle everyday face wash for {w} skin that leaves your face clean and fresh.",
            how_to_use=WASH_USE,
        ))

    items += [
        P("Sunscreens", "Natural Face Sunscreen", "", None, short="Daily sun protection for your face.",
          description="A daily face sunscreen. Message us on WhatsApp for size and price."),
        P("Sunscreens", "Natural Sunscreen", "", None, short="Everyday sun care for face and body.",
          description="An everyday sunscreen. Message us on WhatsApp for size and price."),
        P("Body Butters & Lotions", "Body Butter for Glowing Skin", "250g", 10000,
          short="Rich body butter for a healthy glow.",
          description="A rich, nourishing body butter that melts into skin, leaving it soft and glowing.",
          how_to_use="Massage into clean, slightly damp skin after your bath."),
        P("Body Butters & Lotions", "Brightening & Anti-Aging Body Butter", "250g", 18000,
          short="Brightening body butter for smooth, even-looking skin.",
          description="A luxurious body butter for brighter, smoother-looking skin.",
          how_to_use="Massage into clean, slightly damp skin after your bath.", is_bestseller=True),
        P("Body Butters & Lotions", "Luxe Body Lotion", "", None, short="Silky everyday body lotion.",
          description="A silky body lotion for everyday moisture. Message us on WhatsApp for size and price."),
        P("Body Scrubs", "Turmeric & Honey Body Scrub", "250g", 9000,
          short="Exfoliating scrub with turmeric and honey.",
          description="An exfoliating body scrub with turmeric and honey for smoother, brighter-looking skin.",
          how_to_use="Massage onto wet skin in circular motions 2–3 times a week, then rinse."),
        P("Body Scrubs", "Activated Charcoal Body Scrub", "250g", 10000,
          short="Deep-cleansing scrub with activated charcoal.",
          description=("Gently buffs away dead skin for smoother, brighter-looking skin. Helps refine texture and tone "
                       "while nourishing and moisturizing, leaving skin soft, smooth and refreshed."),
          how_to_use="Massage onto wet skin in circular motions 2–3 times a week, then rinse.",
          image="charcoal-scrub.jpg", is_featured=True, is_bestseller=True),
        P("Body Scrubs", "Natural Body Scrub", "250g", 9000, short="Everyday natural exfoliating scrub.",
          description="A natural exfoliating scrub to keep skin smooth and fresh.",
          how_to_use="Massage onto wet skin in circular motions 2–3 times a week, then rinse."),
        P("Body Scrubs", "Coffee Body Scrub", "250g", 9000, short="Energising coffee exfoliating scrub.",
          description="An invigorating coffee scrub that exfoliates and leaves skin feeling smooth and awake.",
          how_to_use="Massage onto wet skin in circular motions 2–3 times a week, then rinse."),
        P("Body Washes", "Turmeric Body Wash", "250g", 9000, short="Glow-boosting turmeric body wash.",
          description="A turmeric body wash for a fresh, radiant-looking shower routine.", how_to_use=WASH_USE),
        P("Body Washes", "Body Wash", "250ml", 15000, short="Everyday cleansing body wash.",
          description="A gentle daily body wash that cleanses and refreshes.", how_to_use=WASH_USE),
        P("Body Washes", "Natural Body Wash", "250ml", 15000, short="Natural everyday body wash.",
          description="A natural body wash for everyday cleansing.", how_to_use=WASH_USE),
        P("Body Washes", "Milk-Based Body Wash", "", None, short="Creamy, milk-based body wash.",
          description="A creamy, milk-based body wash. Message us on WhatsApp for size and price."),
        P("Soaps", "African Black Soap", "250g", 10000, short="Traditional African black soap.",
          description="Traditional African black soap for a deep yet gentle cleanse.", how_to_use=WASH_USE),
        P("Soaps", "Whipped Body Soap", "250g", 20000, short="For brighter, glowing skin.",
          description=("Specially formulated to cleanse, hydrate and refresh all skin types, including sensitive skin. "
                       "Leaves your skin feeling silky smooth, glowing and pampered after every use. "
                       "Free from sulphates and harsh chemicals."),
          how_to_use="Scoop a small amount, lather on wet skin or a sponge, then rinse.",
          image="whipped-soap-250g.jpg", is_featured=True, is_bestseller=True),
        P("Soaps", "Whipped Body Soap", "500ml", 43000, short="Our whipped body soap in the large jar.",
          description=("Specially formulated to cleanse, hydrate and refresh all skin types, including sensitive skin. "
                       "Leaves your skin feeling silky smooth, glowing and pampered after every use. "
                       "Free from sulphates and harsh chemicals."),
          how_to_use="Scoop a small amount, lather on wet skin or a sponge, then rinse.",
          image="whipped-soap-500ml.jpg"),
        P("Soaps", "Moroccan Soap", "250ml", 15000, short="Moroccan-style cleansing soap.",
          description="A Moroccan-style soap for a rich, deep cleanse.", how_to_use=WASH_USE),
        P("Body Oils", "Shimmering Body Oil – Sunrise Glow", "", None, short="A golden shimmer for your skin.",
          description="A shimmering body oil for a sun-kissed glow. Message us on WhatsApp for size and price."),
    ]
    return items


class Command(BaseCommand):
    help = "Load the Remmy's Glam product catalogue with photos."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete all products and categories first.")
        parser.add_argument(
            "--if-empty", action="store_true",
            help="Only seed a brand-new shop (no products and no categories). Safe to run on every deploy.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["if_empty"] and (Product.objects.exists() or Category.objects.exists()):
            self.stdout.write("Shop already has a catalogue; not seeding.")
            return
        if options["reset"]:
            Product.objects.all().delete()
            Category.objects.all().delete()
            self.stdout.write("Cleared existing products and categories.")

        cats = {}
        for i, (name, icon, desc) in enumerate(CATEGORIES):
            cat, _ = Category.objects.get_or_create(name=name, defaults={"icon": icon, "description": desc, "order": i})
            cats[name] = cat

        created = skipped = 0
        for data in build_products():
            data = dict(data)
            image = data.pop("image", None)
            category = cats[data.pop("category")]
            if Product.objects.filter(name=data["name"], skin_type=data["skin_type"], size=data["size"]).exists():
                skipped += 1
                continue
            product = Product(category=category, **data)
            if image and (SEED_DIR / image).exists():
                with open(SEED_DIR / image, "rb") as fh:
                    product.image.save(image, File(fh), save=False)
            product.save()
            created += 1

        self.stdout.write(self.style.SUCCESS(f"Done: {created} products added, {skipped} already existed."))
