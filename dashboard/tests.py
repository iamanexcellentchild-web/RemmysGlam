from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.test import TestCase
from django.urls import reverse

from remmysglam.testing import CHECKOUT_DATA, make_catalogue, png_upload, reset_path_from, test_settings
from shop.models import Order, OrderItem, Product

User = get_user_model()
PASSWORD = "a-strong-pass-123"


def product_post_data(category, **overrides):
    """Everything the product editor submits (no ingredients/options unless overridden)."""
    data = {
        "name": "Hydrating Toner", "category": category.pk, "skin_type": "dry", "size": "100ml",
        "price": "8000", "old_price": "", "short_description": "", "description": "", "how_to_use": "",
        "in_stock": "on",
        "ingredients-TOTAL_FORMS": "0", "ingredients-INITIAL_FORMS": "0",
        "ingredients-MIN_NUM_FORMS": "0", "ingredients-MAX_NUM_FORMS": "50",
        "variants-TOTAL_FORMS": "0", "variants-INITIAL_FORMS": "0",
        "variants-MIN_NUM_FORMS": "0", "variants-MAX_NUM_FORMS": "50",
    }
    data.update(overrides)
    return data


@test_settings
class DashboardAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = User.objects.create_user("cust", "c@example.com", PASSWORD)
        cls.staff = User.objects.create_user("owner", "o@example.com", PASSWORD, is_staff=True)

    def test_visitors_are_sent_to_login(self):
        url = reverse("dashboard:index")
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_customers_get_the_no_access_page(self):
        self.client.force_login(self.customer)
        for url in [reverse("dashboard:index"), reverse("dashboard:user_list")]:
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), "This area is for store staff", status_code=403)

    def test_staff_can_open_every_page(self):
        data = make_catalogue()
        order = Order.objects.create(total=0, **CHECKOUT_DATA)
        self.client.force_login(self.staff)
        for url in [
            reverse("dashboard:index"),
            reverse("dashboard:product_list"),
            reverse("dashboard:product_create"),
            reverse("dashboard:product_update", args=[data["serum"].pk]),
            reverse("dashboard:product_delete", args=[data["serum"].pk]),
            reverse("dashboard:category_list"),
            reverse("dashboard:category_create"),
            reverse("dashboard:order_list"),
            reverse("dashboard:order_detail", args=[order.pk]),
            reverse("dashboard:order_delete", args=[order.pk]),
            reverse("dashboard:user_list"),
            reverse("dashboard:user_list") + "?role=staff&q=o",
            reverse("dashboard:user_detail", args=[self.customer.pk]),
            reverse("dashboard:user_delete", args=[self.customer.pk]),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


@test_settings
class ProductEditorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("owner", "o@example.com", PASSWORD, is_staff=True)
        cls.category = make_catalogue()["category"]

    def setUp(self):
        self.client.force_login(self.staff)

    def test_staff_adds_product_with_ingredients_options_and_photo(self):
        response = self.client.post(reverse("dashboard:product_create"), product_post_data(
            self.category,
            image=png_upload(),
            **{
                "ingredients-TOTAL_FORMS": "1",
                "ingredients-0-name": "Rose water", "ingredients-0-notes": "", "ingredients-0-order": "0",
                "variants-TOTAL_FORMS": "1",
                "variants-0-name": "250ml", "variants-0-price": "15000", "variants-0-old_price": "",
                "variants-0-in_stock": "on", "variants-0-order": "0",
            },
        ))
        self.assertRedirects(response, reverse("dashboard:product_list"))
        product = Product.objects.get(name="Hydrating Toner")
        self.assertEqual([i.name for i in product.ingredients.all()], ["Rose water"])
        self.assertEqual([(v.name, v.price) for v in product.variants.all()], [("250ml", 15000)])
        self.assertTrue(default_storage.exists(product.image.name))

    def test_replacing_a_photo_removes_the_old_file(self):
        product = Product.objects.create(category=self.category, name="Toner", price=5000, image=png_upload("old.png"))
        old_name = product.image.name
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                reverse("dashboard:product_update", args=[product.pk]),
                product_post_data(self.category, name="Toner", image=png_upload("new.png", "red")),
            )
        product.refresh_from_db()
        self.assertNotEqual(product.image.name, old_name)
        self.assertTrue(default_storage.exists(product.image.name))
        self.assertFalse(default_storage.exists(old_name))

    def test_remove_photo_checkbox_clears_and_deletes_it(self):
        product = Product.objects.create(category=self.category, name="Toner", price=5000, image=png_upload())
        old_name = product.image.name
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                reverse("dashboard:product_update", args=[product.pk]),
                product_post_data(self.category, name="Toner", **{"image-clear": "on"}),
            )
        product.refresh_from_db()
        self.assertFalse(product.image)
        self.assertFalse(default_storage.exists(old_name))

    def test_deleting_a_product_removes_its_photo(self):
        product = Product.objects.create(category=self.category, name="Toner", price=5000, image=png_upload())
        name = product.image.name
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("dashboard:product_delete", args=[product.pk]))
        self.assertRedirects(response, reverse("dashboard:product_list"))
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())
        self.assertFalse(default_storage.exists(name))

    def test_photo_shared_with_another_product_is_kept(self):
        first = Product.objects.create(category=self.category, name="Toner", price=5000, image=png_upload())
        second = Product.objects.create(category=self.category, name="Toner XL", price=9000, image=first.image.name)
        with self.captureOnCommitCallbacks(execute=True):
            first.delete()
        self.assertTrue(default_storage.exists(second.image.name))

    def test_oversized_photo_is_rejected(self):
        with mock.patch("dashboard.forms.MAX_PHOTO_MB", 0):
            response = self.client.post(
                reverse("dashboard:product_create"), product_post_data(self.category, image=png_upload())
            )
        self.assertContains(response, "Please use one under 0 MB")
        self.assertFalse(Product.objects.filter(name="Hydrating Toner").exists())


@test_settings
class ProductBulkActionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("owner", "o@example.com", PASSWORD, is_staff=True)
        cls.data = make_catalogue()

    def setUp(self):
        self.client.force_login(self.staff)
        self.ids = [self.data["serum"].pk, self.data["sunscreen"].pk]

    def bulk(self, action, **extra):
        return self.client.post(reverse("dashboard:product_bulk"), {"ids": self.ids, "action": action, **extra})

    def test_mark_selected_sold_out_then_back_in_stock(self):
        self.assertRedirects(self.bulk("sold_out"), reverse("dashboard:product_list"))
        self.assertEqual(Product.objects.filter(pk__in=self.ids, in_stock=False).count(), 2)
        self.bulk("in_stock")
        self.assertEqual(Product.objects.filter(pk__in=self.ids, in_stock=True).count(), 2)

    def test_delete_asks_for_confirmation_first(self):
        response = self.bulk("delete")
        self.assertContains(response, "Delete 2 products?")
        self.assertEqual(Product.objects.filter(pk__in=self.ids).count(), 2)

        self.assertRedirects(self.bulk("delete", confirm="yes"), reverse("dashboard:product_list"))
        self.assertFalse(Product.objects.filter(pk__in=self.ids).exists())

    def test_nothing_selected_changes_nothing(self):
        response = self.client.post(reverse("dashboard:product_bulk"), {"action": "sold_out"}, follow=True)
        self.assertContains(response, "Tick at least one product")
        self.assertFalse(Product.objects.filter(in_stock=False).exists())

    def test_returns_to_the_filtered_list(self):
        back = reverse("dashboard:product_list") + "?stock=in&page=1"
        self.assertRedirects(self.bulk("sold_out", next=back), back)


@test_settings
class OrderDeleteTests(TestCase):
    def test_staff_can_delete_a_test_order(self):
        staff = User.objects.create_user("owner", "o@example.com", PASSWORD, is_staff=True)
        order = Order.objects.create(total=0, **CHECKOUT_DATA)
        self.client.force_login(staff)
        self.assertContains(self.client.get(reverse("dashboard:order_delete", args=[order.pk])), "Cancelled instead")
        self.assertRedirects(self.client.post(reverse("dashboard:order_delete", args=[order.pk])), reverse("dashboard:order_list"))
        self.assertFalse(Order.objects.exists())


@test_settings
class CustomerManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_superuser("remmy", "remmy@example.com", PASSWORD)
        cls.staff = User.objects.create_user("helper", "h@example.com", PASSWORD, is_staff=True)
        cls.other_staff = User.objects.create_user("helper2", "h2@example.com", PASSWORD, is_staff=True)
        cls.customer = User.objects.create_user("ada", "ada@example.com", PASSWORD, first_name="Ada")

    def act(self, target, action):
        return self.client.post(reverse("dashboard:user_detail", args=[target.pk]), {"action": action})

    def test_list_shows_accounts_and_filters(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("dashboard:user_list"))
        for name in ["remmy", "helper", "ada"]:
            self.assertContains(response, f"@{name}")
        response = self.client.get(reverse("dashboard:user_list") + "?role=customers")
        self.assertContains(response, "@ada")
        self.assertNotContains(response, "@helper")

    def test_staff_can_disable_and_re_enable_a_customer(self):
        self.client.force_login(self.staff)
        self.act(self.customer, "toggle_active")
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_active)
        self.act(self.customer, "toggle_active")
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_active)

    def test_staff_cannot_change_other_staff_or_the_owner(self):
        self.client.force_login(self.staff)
        for target in (self.other_staff, self.owner):
            with self.subTest(target=target.username):
                response = self.act(target, "toggle_active")
                self.assertRedirects(response, reverse("dashboard:user_detail", args=[target.pk]))
                target.refresh_from_db()
                self.assertTrue(target.is_active)

    def test_only_the_owner_can_give_dashboard_access(self):
        self.client.force_login(self.staff)
        self.act(self.customer, "toggle_staff")
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_staff)

        self.client.force_login(self.owner)
        self.act(self.customer, "toggle_staff")
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_staff)

    def test_nobody_can_lock_themselves_out(self):
        self.client.force_login(self.owner)
        self.act(self.owner, "toggle_active")
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.is_active)
        self.client.post(reverse("dashboard:user_delete", args=[self.owner.pk]))
        self.assertTrue(User.objects.filter(pk=self.owner.pk).exists())

    def test_reset_link_lets_the_customer_choose_a_new_password(self):
        Order.objects.create(user=self.customer, total=0, **CHECKOUT_DATA)  # gives us their WhatsApp number
        self.client.force_login(self.staff)
        response = self.act(self.customer, "reset_link")
        self.assertContains(response, "Password reset link for ada")
        self.assertContains(response, "https://wa.me/2348030000000?text=")
        path = reset_path_from(response.content.decode())

        customer_browser = self.client_class()
        page = customer_browser.get(path, follow=True)
        customer_browser.post(page.redirect_chain[-1][0], {"new_password1": "brand-new-pass-456", "new_password2": "brand-new-pass-456"})
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.check_password("brand-new-pass-456"))

    def test_deleting_a_customer_keeps_their_orders_as_guest_orders(self):
        order = Order.objects.create(user=self.customer, total=0, **CHECKOUT_DATA)
        OrderItem.objects.create(order=order, product_name="Serum", price=1000, quantity=1)
        self.client.force_login(self.staff)
        response = self.client.post(reverse("dashboard:user_delete", args=[self.customer.pk]))
        self.assertRedirects(response, reverse("dashboard:user_list"))
        self.assertFalse(User.objects.filter(pk=self.customer.pk).exists())
        order.refresh_from_db()
        self.assertIsNone(order.user)
        self.assertEqual(order.items.count(), 1)


@test_settings
class StaffStorefrontTests(TestCase):
    """Staff get admin tools on the public site; customers never see them."""

    @classmethod
    def setUpTestData(cls):
        cls.data = make_catalogue()
        cls.staff = User.objects.create_user("owner", "o@example.com", PASSWORD, is_staff=True)
        cls.customer = User.objects.create_user("ada", "ada@example.com", PASSWORD)

    def pages(self):
        serum, category = self.data["serum"], self.data["category"]
        return [reverse("shop:home"), reverse("shop:product_list"), category.get_absolute_url(), serum.get_absolute_url()]

    def test_customers_and_visitors_see_no_admin_tools(self):
        for who in (None, self.customer):
            if who:
                self.client.force_login(who)
            for url in self.pages():
                with self.subTest(who=who and who.username, url=url):
                    html = self.client.get(url).content.decode()
                    self.assertNotIn("admin-bar", html)
                    self.assertNotIn("/dashboard/", html)

    def test_staff_get_admin_bar_on_every_page(self):
        self.client.force_login(self.staff)
        for url in self.pages():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'class="admin-bar"')
                self.assertContains(response, reverse("dashboard:product_create"))

    def test_staff_see_edit_buttons_on_product_cards(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("shop:product_list"))
        self.assertContains(response, reverse("dashboard:product_update", args=[self.data["serum"].pk]))

    def test_staff_see_product_admin_tools(self):
        serum = self.data["serum"]
        serum.image = png_upload()
        serum.save()
        self.client.force_login(self.staff)
        response = self.client.get(serum.get_absolute_url())
        for url in [
            reverse("dashboard:product_update", args=[serum.pk]),
            reverse("dashboard:product_toggle_stock", args=[serum.pk]),
            reverse("dashboard:product_remove_photo", args=[serum.pk]),
            reverse("dashboard:product_delete", args=[serum.pk]),
        ]:
            self.assertContains(response, url)

    def test_category_page_offers_add_product_there(self):
        category = self.data["category"]
        self.client.force_login(self.staff)
        response = self.client.get(category.get_absolute_url())
        add_url = f"{reverse('dashboard:product_create')}?category={category.pk}"
        self.assertContains(response, add_url)
        self.assertContains(response, reverse("dashboard:category_update", args=[category.pk]))
        form = self.client.get(add_url)
        self.assertContains(form, f'<option value="{category.pk}" selected>')

    def test_remove_photo_from_product_page(self):
        serum = self.data["serum"]
        serum.image = png_upload()
        serum.save()
        name = serum.image.name
        self.client.force_login(self.staff)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("dashboard:product_remove_photo", args=[serum.pk]), {"next": serum.get_absolute_url()}
            )
        self.assertRedirects(response, serum.get_absolute_url())
        serum.refresh_from_db()
        self.assertFalse(serum.image)
        self.assertFalse(default_storage.exists(name))

    def test_customers_cannot_use_admin_actions(self):
        serum = self.data["serum"]
        self.client.force_login(self.customer)
        response = self.client.post(reverse("dashboard:product_toggle_stock", args=[serum.pk]))
        self.assertEqual(response.status_code, 403)
        serum.refresh_from_db()
        self.assertTrue(serum.in_stock)

    def test_staff_land_in_the_dashboard_after_login(self):
        response = self.client.post(reverse("accounts:login"), {"username": "owner", "password": PASSWORD})
        self.assertRedirects(response, reverse("dashboard:index"))

    def test_customers_land_in_the_shop_after_login(self):
        response = self.client.post(reverse("accounts:login"), {"username": "ada", "password": PASSWORD})
        self.assertRedirects(response, reverse("shop:home"))

    def test_login_still_returns_staff_to_the_page_they_asked_for(self):
        target = self.data["serum"].get_absolute_url()
        response = self.client.post(reverse("accounts:login"), {"username": "owner", "password": PASSWORD, "next": target})
        self.assertRedirects(response, target)
