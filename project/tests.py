# Skillflow — self-hosted certification tracker for IT and security professionals
# Copyright (C) 2026  Adam Clements
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the GNU General Public License
# (or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
from django.conf import settings
from django.core.asgi import get_asgi_application
from django.core.wsgi import get_wsgi_application
from django.test import SimpleTestCase
from django.urls import resolve


class ProjectConfigurationTests(SimpleTestCase):
    def test_secret_key_is_configured(self):
        self.assertTrue(settings.SECRET_KEY)

    def test_allowed_hosts_include_localhost(self):
        self.assertIn('localhost', settings.ALLOWED_HOSTS)
        self.assertIn('127.0.0.1', settings.ALLOWED_HOSTS)

    def test_login_url_points_to_login_page(self):
        self.assertEqual(settings.LOGIN_URL, '/accounts/login/')

    def test_login_redirect_url_points_to_dashboard(self):
        self.assertEqual(settings.LOGIN_REDIRECT_URL, '/skillflow/')

    def test_logout_redirect_url_points_to_landing_page(self):
        self.assertEqual(settings.LOGOUT_REDIRECT_URL, '/')


class ProjectUrlTests(SimpleTestCase):
    def test_landing_page_resolves_to_index(self):
        match = resolve('/')
        self.assertEqual(match.view_name, 'index')

    def test_about_page_resolves_to_about(self):
        match = resolve('/about/')
        self.assertEqual(match.view_name, 'about')

    def test_dashboard_resolves_to_dashboard(self):
        match = resolve('/skillflow/')
        self.assertEqual(match.view_name, 'skillflow:dashboard')

    def test_cert_add_resolves_to_cert_add(self):
        match = resolve('/skillflow/certs/add/')
        self.assertEqual(match.view_name, 'skillflow:cert-add')

    def test_account_login_resolves_to_allauth_login(self):
        match = resolve('/accounts/login/')
        self.assertEqual(match.view_name, 'account_login')


class ProjectApplicationTests(SimpleTestCase):
    def test_wsgi_application_is_available(self):
        self.assertTrue(callable(get_wsgi_application()))

    def test_asgi_application_is_available(self):
        self.assertTrue(callable(get_asgi_application()))
