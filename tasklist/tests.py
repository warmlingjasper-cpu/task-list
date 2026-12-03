
from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse

from .models import Task


User = get_user_model()


class TaskSecurityTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="user_one",
            password="TestPassword123!"
        )

        self.other_user = User.objects.create_user(
            username="user_two",
            password="TestPassword123!"
        )

        self.task = Task.objects.create(
            user=self.user,
            title="My private task",
            description="Private description"
        )

        self.other_task = Task.objects.create(
            user=self.other_user,
            title="Other user's task",
            description="This belongs to another user"
        )

    def test_unauthenticated_user_cannot_access_task_list(self):
        response = self.client.get(reverse("tasklist"))

        self.assertEqual(response.status_code, 302)

    def test_user_can_only_see_own_tasks(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("tasklist"))

        self.assertContains(response, "My private task")
        self.assertNotContains(response, "Other user's task")

    def test_user_cannot_update_another_users_task(self):
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("task_update", args=[self.other_task.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_user_cannot_delete_another_users_task(self):
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("task_delete", args=[self.other_task.pk])
        )

        self.assertEqual(response.status_code, 404)

        self.assertTrue(
            Task.objects.filter(pk=self.other_task.pk).exists()
        )

    def test_new_task_is_assigned_to_authenticated_user(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("task_create"),
            {
                "title": "New task",
                "description": "Created securely",
                "status": Task.Status.PENDING,
                "user": self.other_user.pk,
            }
        )

        self.assertEqual(response.status_code, 302)

        new_task = Task.objects.get(title="New task")

        self.assertEqual(new_task.user, self.user)
        self.assertNotEqual(new_task.user, self.other_user)

    def test_description_cannot_exceed_300_characters(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("task_create"),
            {
                "title": "Invalid task",
                "description": "A" * 301,
                "status": Task.Status.PENDING,
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Task.objects.filter(title="Invalid task").exists()
        )

    def test_end_date_cannot_be_before_start_date(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("task_create"),
            {
                "title": "Invalid dates",
                "description": "Testing date validation",
                "status": Task.Status.PENDING,
                "start_date": "2026-12-20",
                "end_date": "2026-12-10",
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Task.objects.filter(title="Invalid dates").exists()
        )


class TaskCSRFSecurityTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="csrf_user",
            password="TestPassword123!"
        )

    def test_post_without_csrf_token_is_rejected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.post(
            reverse("task_create"),
            {
                "title": "CSRF attack",
                "description": "Testing CSRF protection",
                "status": Task.Status.PENDING,
            }
        )

        self.assertEqual(response.status_code, 403)

    def test_post_with_valid_csrf_token_is_accepted(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        # Request a page that contains a CSRF token.
        client.get(reverse("task_create"))

        # Retrieve the CSRF cookie.
        csrf_token = client.cookies["csrftoken"].value

        response = client.post(
            reverse("task_create"),
            {
                "title": "Valid CSRF task",
                "description": "Testing valid CSRF token",
                "status": Task.Status.PENDING,
            },
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, 302)

        self.assertTrue(
            Task.objects.filter(
                title="Valid CSRF task",
                user=self.user
            ).exists()
        )
