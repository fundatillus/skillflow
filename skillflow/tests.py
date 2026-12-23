# Skillflow — self-hosted certification tracker for IT and security professionals
# Copyright (C) 2026  Adam Clements
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.



import os
import subprocess
import sys
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import RequestFactory, override_settings
from django.urls import reverse

from .adapters import AccountAdapter
from .forms import CertificationRecordForm, ContinuingEducationRecordForm
from .models import (
    Certification,
    CertificationRecord,
    CertificationVendor,
    ContinuingEducationRecord,
)


@pytest.fixture
def user(db):
    return User.objects.create_user(username='testuser', password='test-password-12345')


@pytest.fixture
def other_user(db):
    return User.objects.create_user(username='otheruser', password='test-password-12345')


@pytest.fixture
def vendor(db):
    return CertificationVendor.objects.create(name='CompTIA', short_name='CompTIA')


@pytest.fixture
def certification(db, vendor):
    return Certification.objects.create(
        name='Security+',
        short_name='Security+',
        vendor_id_fk=vendor,
        valid_term_months=24,
        units_required=30,
    )


@pytest.fixture
def record(db, user, certification):
    return CertificationRecord.objects.create(
        user=user,
        cert_id_fk=certification,
        cert_number='SEC-001',
        eff_date=date(2026, 1, 15),
    )


@pytest.fixture
def ce_record(db, user):
    return ContinuingEducationRecord.objects.create(
        user=user,
        title='SANS Training',
        presenter='SANS Institute',
        date=date(2026, 2, 10),
        hours=Decimal('15.00'),
    )


class AccountAdapterTests:
    def test_get_client_ip_from_x_real_ip(self):
        request = RequestFactory().get('/')
        request.META['HTTP_X_REAL_IP'] = '203.0.113.10'
        adapter = AccountAdapter()
        assert adapter.get_client_ip(request) == '203.0.113.10'

    def test_get_client_ip_from_forwarded_for_header(self):
        request = RequestFactory().get('/')
        request.META['HTTP_X_FORWARDED_FOR'] = '203.0.113.10, 198.51.100.20'
        adapter = AccountAdapter()
        assert adapter.get_client_ip(request) == '203.0.113.10'

    def test_get_client_ip_falls_back_to_remote_addr(self):
        request = RequestFactory().get('/')
        adapter = AccountAdapter()
        assert adapter.get_client_ip(request) == '127.0.0.1'

    def test_get_client_ip_returns_none_when_unavailable(self):
        request = RequestFactory().get('/')
        del request.META['REMOTE_ADDR']
        adapter = AccountAdapter()
        assert adapter.get_client_ip(request) is None


class CertificationModelTests:
    def test_vendor_str(self, vendor):
        assert str(vendor) == 'CompTIA'

    def test_certification_str(self, certification):
        assert str(certification) == 'Security+'

    def test_certification_record_str(self, record, user):
        assert str(record) == f'Security+ ({user.username})'

    def test_certification_record_expiration_date(self, record):
        assert record.exp_date == date(2028, 1, 15)

    def test_certification_record_status_active(self, user, certification):
        cert_record = CertificationRecord.objects.create(
            user=user,
            cert_id_fk=certification,
            eff_date=date.today(),
        )
        assert cert_record.status == 'active'

    def test_certification_record_status_expiring(self, user, vendor):
        cert = Certification.objects.create(
            name='Shortlived',
            short_name='SL',
            vendor_id_fk=vendor,
            valid_term_months=1,
            units_required=30,
        )
        cert_record = CertificationRecord.objects.create(
            user=user,
            cert_id_fk=cert,
            eff_date=date.today(),
        )
        assert cert_record.status == 'expiring'

    def test_certification_record_status_expired(self, user, certification):
        cert_record = CertificationRecord.objects.create(
            user=user,
            cert_id_fk=certification,
            eff_date=date(2020, 1, 15),
        )
        assert cert_record.status == 'expired'

    def test_certification_record_status_unknown(self, user):
        cert_record = CertificationRecord.objects.create(
            user=user,
            cert_id_fk=None,
            eff_date=date(2026, 1, 15),
        )
        assert cert_record.status == 'unknown'


class ContinuingEducationModelTests:
    def test_ce_record_str(self, ce_record):
        assert str(ce_record) == 'SANS Institute - SANS Training'


class CertificationRecordFormTests:
    def test_form_is_valid_with_required_data(self, certification):
        form = CertificationRecordForm(
            {
                'cert_id_fk': certification.pk,
                'cert_number': 'SEC-001',
                'eff_date': '2026-01-15',
            }
        )
        assert form.is_valid()

    def test_form_is_invalid_without_effective_date(self, certification):
        form = CertificationRecordForm(
            {
                'cert_id_fk': certification.pk,
                'cert_number': 'SEC-001',
                'eff_date': '',
            }
        )
        assert not form.is_valid()


class ContinuingEducationRecordFormTests:
    def test_form_is_valid_with_required_data(self, record):
        form = ContinuingEducationRecordForm(
            {
                'title': 'SANS Training',
                'presenter': 'SANS Institute',
                'date': '2026-02-10',
                'hours': '8.50',
                'applicable_certs': [record.pk],
            }
        )
        assert form.is_valid()

    def test_form_is_invalid_without_hours(self, record):
        form = ContinuingEducationRecordForm(
            {
                'title': 'SANS Training',
                'presenter': 'SANS Institute',
                'date': '2026-02-10',
                'hours': '',
                'applicable_certs': [record.pk],
            }
        )
        assert not form.is_valid()


class DashboardTests:
    @pytest.mark.django_db
    def test_requires_authentication(self, client):
        response = client.get(reverse('skillflow:dashboard'))
        assert response.status_code == 302
        assert response.url.startswith('/accounts/login/')

    @pytest.mark.django_db
    def test_empty_dashboard(self, client, user):
        client.force_login(user)
        response = client.get(reverse('skillflow:dashboard'))
        assert response.status_code == 200
        assert 'No certifications yet.' in response.content.decode()

    @pytest.mark.django_db
    def test_dashboard_lists_only_own_certifications(
        self, client, user, other_user, certification, record
    ):
        other_certification = Certification.objects.create(
            name='CySA+',
            short_name='CySA+',
            vendor_id_fk=certification.vendor_id_fk,
            valid_term_months=24,
            units_required=30,
        )
        CertificationRecord.objects.create(
            user=other_user,
            cert_id_fk=other_certification,
            cert_number='CY-001',
            eff_date=date(2026, 2, 1),
        )
        client.force_login(user)
        response = client.get(reverse('skillflow:dashboard'))
        assert response.status_code == 200
        content = response.content.decode()
        assert 'Security+' in content
        assert 'CySA+' not in content

    @pytest.mark.django_db
    def test_dashboard_shows_ce_progress(self, client, user, record, ce_record):
        ce_record.applicable_certs.add(record)
        client.force_login(user)
        response = client.get(reverse('skillflow:dashboard'))
        assert response.status_code == 200
        content = response.content.decode()
        assert 'width: 50%' in content


class CertificationAddTests:
    @pytest.mark.django_db
    def test_requires_authentication(self, client):
        response = client.get(reverse('skillflow:cert-add'))
        assert response.status_code == 302
        assert response.url.startswith('/accounts/login/')

    @pytest.mark.django_db
    def test_get_shows_add_form(self, client, user):
        client.force_login(user)
        response = client.get(reverse('skillflow:cert-add'))
        assert response.status_code == 200
        assert 'Add Certification' in response.content.decode()

    @pytest.mark.django_db
    def test_post_valid_creates_record(self, client, user, certification):
        client.force_login(user)
        response = client.post(
            reverse('skillflow:cert-add'),
            {
                'cert_id_fk': certification.pk,
                'cert_number': 'SEC-001',
                'eff_date': '2026-01-15',
            },
        )
        assert response.status_code == 302
        assert response.url == reverse('skillflow:dashboard')
        assert CertificationRecord.objects.filter(
            user=user,
            cert_number='SEC-001',
            eff_date=date(2026, 1, 15),
        ).exists()

    @pytest.mark.django_db
    def test_post_invalid_does_not_create_record(self, client, user, certification):
        client.force_login(user)
        response = client.post(
            reverse('skillflow:cert-add'),
            {
                'cert_id_fk': certification.pk,
                'cert_number': 'SEC-001',
                'eff_date': '',
            },
        )
        assert response.status_code == 200
        assert not CertificationRecord.objects.filter(user=user).exists()


class CertificationEditTests:
    @pytest.mark.django_db
    def test_requires_authentication(self, client):
        response = client.get(reverse('skillflow:cert-edit', args=[1]))
        assert response.status_code == 302
        assert response.url.startswith('/accounts/login/')

    @pytest.mark.django_db
    def test_get_shows_edit_form(self, client, user, record):
        client.force_login(user)
        response = client.get(reverse('skillflow:cert-edit', args=[record.pk]))
        assert response.status_code == 200
        assert 'Edit Certification' in response.content.decode()

    @pytest.mark.django_db
    def test_post_updates_record(self, client, user, record):
        client.force_login(user)
        response = client.post(
            reverse('skillflow:cert-edit', args=[record.pk]),
            {
                'cert_id_fk': record.cert_id_fk.pk,
                'cert_number': 'SEC-002',
                'eff_date': '2026-03-01',
            },
        )
        assert response.status_code == 302
        record.refresh_from_db()
        assert record.cert_number == 'SEC-002'
        assert record.eff_date == date(2026, 3, 1)

    @pytest.mark.django_db
    def test_cannot_edit_other_users_record(self, client, other_user, record):
        client.force_login(other_user)
        response = client.get(reverse('skillflow:cert-edit', args=[record.pk]))
        assert response.status_code == 404


class CertificationDeleteTests:
    @pytest.mark.django_db
    def test_requires_authentication(self, client):
        response = client.get(reverse('skillflow:cert-delete', args=[1]))
        assert response.status_code == 302
        assert response.url.startswith('/accounts/login/')

    @pytest.mark.django_db
    def test_get_shows_confirmation(self, client, user, record):
        client.force_login(user)
        response = client.get(reverse('skillflow:cert-delete', args=[record.pk]))
        assert response.status_code == 200
        assert 'Remove Certification' in response.content.decode()

    @pytest.mark.django_db
    def test_post_deletes_record(self, client, user, record):
        client.force_login(user)
        response = client.post(reverse('skillflow:cert-delete', args=[record.pk]))
        assert response.status_code == 302
        assert not CertificationRecord.objects.filter(pk=record.pk).exists()

    @pytest.mark.django_db
    def test_cannot_delete_other_users_record(self, client, other_user, record):
        client.force_login(other_user)
        response = client.get(reverse('skillflow:cert-delete', args=[record.pk]))
        assert response.status_code == 404


class CertificationDetailTests:
    @pytest.mark.django_db
    def test_requires_authentication(self, client):
        response = client.get(reverse('skillflow:cert-detail', args=[1]))
        assert response.status_code == 302
        assert response.url.startswith('/accounts/login/')

    @pytest.mark.django_db
    def test_get_shows_record_details(self, client, user, record, ce_record):
        client.force_login(user)
        response = client.get(reverse('skillflow:cert-detail', args=[record.pk]))
        assert response.status_code == 200
        assert 'Security+' in response.content.decode()
        assert 'CE Logged' in response.content.decode()

    @pytest.mark.django_db
    def test_cannot_view_other_users_record(self, client, other_user, record):
        client.force_login(other_user)
        response = client.get(reverse('skillflow:cert-detail', args=[record.pk]))
        assert response.status_code == 404


class ContinuingEducationAddTests:
    @pytest.mark.django_db
    def test_requires_authentication(self, client):
        response = client.get(reverse('skillflow:ce-add'))
        assert response.status_code == 302
        assert response.url.startswith('/accounts/login/')

    @pytest.mark.django_db
    def test_get_shows_add_form(self, client, user, record):
        client.force_login(user)
        response = client.get(reverse('skillflow:ce-add'))
        assert response.status_code == 200
        assert 'Add CE Record' in response.content.decode()

    @pytest.mark.django_db
    def test_post_valid_creates_record_and_links_cert(self, client, user, record):
        client.force_login(user)
        response = client.post(
            reverse('skillflow:ce-add'),
            {
                'title': 'SANS Training',
                'presenter': 'SANS Institute',
                'date': '2026-02-10',
                'hours': '15.00',
                'applicable_certs': [record.pk],
            },
        )
        assert response.status_code == 302
        ce = ContinuingEducationRecord.objects.get(user=user)
        assert ce.title == 'SANS Training'
        assert ce.presenter == 'SANS Institute'
        assert ce.hours == Decimal('15.00')
        assert list(ce.applicable_certs.all()) == [record]


class ContinuingEducationEditTests:
    @pytest.mark.django_db
    def test_requires_authentication(self, client):
        response = client.get(reverse('skillflow:ce-edit', args=[1]))
        assert response.status_code == 302
        assert response.url.startswith('/accounts/login/')

    @pytest.mark.django_db
    def test_get_shows_edit_form(self, client, user, ce_record):
        client.force_login(user)
        response = client.get(reverse('skillflow:ce-edit', args=[ce_record.pk]))
        assert response.status_code == 200
        assert 'Edit CE Record' in response.content.decode()

    @pytest.mark.django_db
    def test_post_updates_record(self, client, user, record, ce_record):
        client.force_login(user)
        response = client.post(
            reverse('skillflow:ce-edit', args=[ce_record.pk]),
            {
                'title': 'SANS Training Plus',
                'presenter': 'SANS Institute',
                'date': '2026-03-10',
                'hours': '20.00',
                'applicable_certs': [record.pk],
            },
        )
        assert response.status_code == 302
        ce_record.refresh_from_db()
        assert ce_record.title == 'SANS Training Plus'
        assert ce_record.hours == Decimal('20.00')

    @pytest.mark.django_db
    def test_cannot_edit_other_users_record(self, client, other_user, ce_record):
        client.force_login(other_user)
        response = client.get(reverse('skillflow:ce-edit', args=[ce_record.pk]))
        assert response.status_code == 404


class ContinuingEducationDeleteTests:
    @pytest.mark.django_db
    def test_requires_authentication(self, client):
        response = client.get(reverse('skillflow:ce-delete', args=[1]))
        assert response.status_code == 302
        assert response.url.startswith('/accounts/login/')

    @pytest.mark.django_db
    def test_get_shows_confirmation(self, client, user, ce_record):
        client.force_login(user)
        response = client.get(reverse('skillflow:ce-delete', args=[ce_record.pk]))
        assert response.status_code == 200
        assert 'Delete CE Record' in response.content.decode()

    @pytest.mark.django_db
    def test_post_deletes_record(self, client, user, ce_record):
        client.force_login(user)
        response = client.post(reverse('skillflow:ce-delete', args=[ce_record.pk]))
        assert response.status_code == 302
        assert not ContinuingEducationRecord.objects.filter(pk=ce_record.pk).exists()

    @pytest.mark.django_db
    def test_cannot_delete_other_users_record(self, client, other_user, ce_record):
        client.force_login(other_user)
        response = client.get(reverse('skillflow:ce-delete', args=[ce_record.pk]))
        assert response.status_code == 404


class CertificateServingTests:
    @pytest.mark.django_db
    def test_404_when_no_certificate_file(self, client, user):
        ce = ContinuingEducationRecord.objects.create(
            user=user,
            title='SANS Training',
            presenter='SANS Institute',
            date=date(2026, 2, 10),
            hours=Decimal('15.00'),
        )
        client.force_login(user)
        response = client.get(reverse('skillflow:ce-certificate', args=[ce.pk]))
        assert response.status_code == 404

    @pytest.mark.django_db
    def test_serves_certificate_file(self, client, user, tmp_path):
        with override_settings(MEDIA_ROOT=tmp_path):
            ce = ContinuingEducationRecord.objects.create(
                user=user,
                title='SANS Training',
                presenter='SANS Institute',
                date=date(2026, 2, 10),
                hours=Decimal('15.00'),
                certificate_file=SimpleUploadedFile(
                    'cert.pdf',
                    b'%PDF-1.4 fake certificate content',
                    content_type='application/pdf',
                ),
            )
            client.force_login(user)
            response = client.get(reverse('skillflow:ce-certificate', args=[ce.pk]))
        assert response.status_code == 200


@pytest.fixture
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def ce_with_file(media_root, ce_record, record):
    ce_record.certificate_file = SimpleUploadedFile('cert.pdf', b'%PDF-1.4 fake')
    ce_record.save()
    ce_record.applicable_certs.add(record)
    return ce_record


def ce_form_data(record, **extra):
    return {
        'title': 'SANS Training',
        'presenter': 'SANS Institute',
        'date': '2026-02-10',
        'hours': '15.00',
        'applicable_certs': [record.pk],
        **extra,
    }


class UploadPrivacyTests:
    def test_other_users_and_anonymous_visitors_are_refused(self, client, other_user, ce_with_file):
        url = reverse('skillflow:ce-certificate', args=[ce_with_file.pk])
        assert client.get(url).status_code == 302
        client.force_login(other_user)
        assert client.get(url).status_code == 404

    def test_media_url_is_not_routed(self):
        # Checked in a subprocess because pytest forces DEBUG off, which would
        # hide a debug-only media route.
        code = (
            "import django; django.setup()\n"
            "from django.urls import Resolver404, resolve\n"
            "try:\n    resolve('/media/ce_certificates/cert.pdf')\n"
            "except Resolver404:\n    print('not routed')\n"
        )
        env = {**os.environ, 'DJANGO_SETTINGS_MODULE': 'project.settings', 'DJANGO_DEBUG': 'True'}
        result = subprocess.run(
            [sys.executable, '-c', code], env=env, capture_output=True, text=True, check=True,
        )
        assert result.stdout.strip() == 'not routed'

    def test_file_is_only_readable_by_app_user(self, media_root, ce_with_file):
        path = media_root / ce_with_file.certificate_file.name
        assert path.stat().st_mode & 0o777 == 0o600
        assert path.parent.stat().st_mode & 0o777 == 0o700

    def test_safe_file_is_displayed_and_not_cached(self, client, user, ce_with_file):
        client.force_login(user)
        response = client.get(reverse('skillflow:ce-certificate', args=[ce_with_file.pk]))
        assert response['Content-Disposition'].startswith('inline')
        assert response['Cache-Control'] == 'private, no-store'

    def test_existing_unsafe_file_is_downloaded(self, client, user, media_root, ce_record):
        ce_record.certificate_file = SimpleUploadedFile('old.html', b'<script></script>')
        ce_record.save()
        client.force_login(user)
        response = client.get(reverse('skillflow:ce-certificate', args=[ce_record.pk]))
        assert response['Content-Disposition'].startswith('attachment')

    def test_edit_form_links_to_protected_view(self, client, user, ce_with_file):
        client.force_login(user)
        response = client.get(reverse('skillflow:ce-edit', args=[ce_with_file.pk]))
        content = response.content.decode()
        assert reverse('skillflow:ce-certificate', args=[ce_with_file.pk]) in content
        assert '/media/' not in content

    def test_admin_does_not_expose_file(self, client, admin_user, ce_with_file):
        client.force_login(admin_user)
        response = client.get(
            reverse('admin:skillflow_continuingeducationrecord_change', args=[ce_with_file.pk])
        )
        assert response.status_code == 200
        assert 'certificate_file' not in response.content.decode()


class UploadValidationTests:
    @pytest.mark.parametrize('name', ['cert.pdf', 'cert.PNG', 'cert.jpg', 'cert.jpeg'])
    def test_accepts_safe_types(self, record, name):
        form = ContinuingEducationRecordForm(
            ce_form_data(record), {'certificate_file': SimpleUploadedFile(name, b'data')},
        )
        assert form.is_valid()

    @pytest.mark.parametrize('name', ['cert.html', 'cert.svg', 'cert.pdf.html', 'cert'])
    def test_rejects_other_types(self, record, name):
        form = ContinuingEducationRecordForm(
            ce_form_data(record), {'certificate_file': SimpleUploadedFile(name, b'data')},
        )
        assert 'certificate_file' in form.errors

    def test_rejects_large_files(self, record):
        upload = SimpleUploadedFile('cert.pdf', b'data')
        upload.size = 10 * 1024 * 1024 + 1
        form = ContinuingEducationRecordForm(ce_form_data(record), {'certificate_file': upload})
        assert 'certificate_file' in form.errors


class UploadCleanupTests:
    def test_delete_removes_file(
        self, client, user, media_root, ce_with_file, django_capture_on_commit_callbacks,
    ):
        path = media_root / ce_with_file.certificate_file.name
        client.force_login(user)
        with django_capture_on_commit_callbacks(execute=True):
            client.post(reverse('skillflow:ce-delete', args=[ce_with_file.pk]))
        assert not path.exists()

    def test_deleting_user_removes_file(
        self, user, media_root, ce_with_file, django_capture_on_commit_callbacks,
    ):
        path = media_root / ce_with_file.certificate_file.name
        with django_capture_on_commit_callbacks(execute=True):
            user.delete()
        assert not path.exists()

    @pytest.mark.parametrize('replace', [True, False])
    def test_replacing_or_clearing_removes_old_file(
        self, client, user, record, media_root, ce_with_file, replace,
        django_capture_on_commit_callbacks,
    ):
        old_path = media_root / ce_with_file.certificate_file.name
        extra = (
            {'certificate_file': SimpleUploadedFile('new.pdf', b'new')}
            if replace else {'certificate_file-clear': 'on'}
        )
        client.force_login(user)
        with django_capture_on_commit_callbacks(execute=True):
            client.post(
                reverse('skillflow:ce-edit', args=[ce_with_file.pk]), ce_form_data(record, **extra),
            )
        ce_with_file.refresh_from_db()
        assert not old_path.exists()
        assert bool(ce_with_file.certificate_file) is replace
        if replace:
            assert (media_root / ce_with_file.certificate_file.name).exists()

    def test_editing_other_fields_keeps_file(
        self, client, user, record, media_root, ce_with_file, django_capture_on_commit_callbacks,
    ):
        path = media_root / ce_with_file.certificate_file.name
        client.force_login(user)
        with django_capture_on_commit_callbacks(execute=True):
            client.post(
                reverse('skillflow:ce-edit', args=[ce_with_file.pk]),
                ce_form_data(record, title='Renamed'),
            )
        ce_with_file.refresh_from_db()
        assert ce_with_file.title == 'Renamed'
        assert path.exists()


@pytest.fixture
def unused_file(media_root):
    path = media_root / 'ce_certificates' / 'unused.pdf'
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b'unused')
    os.utime(path, (0, 0))
    return path


@pytest.fixture
def used_file(media_root, ce_with_file):
    path = media_root / ce_with_file.certificate_file.name
    os.utime(path, (0, 0))
    return path


class CleanUploadsCommandTests:
    def test_report_changes_nothing(self, used_file, unused_file, capsys):
        call_command('clean_uploads')
        output = capsys.readouterr().out
        assert 'unused.pdf' in output
        assert used_file.name not in output
        assert 'nothing was changed' in output
        assert used_file.exists()
        assert unused_file.exists()

    def test_delete_removes_only_unused_files(self, used_file, unused_file, monkeypatch):
        monkeypatch.setattr('builtins.input', lambda prompt: 'delete')
        call_command('clean_uploads', '--delete')
        assert used_file.exists()
        assert not unused_file.exists()

    def test_delete_needs_confirmation(self, used_file, unused_file, monkeypatch):
        monkeypatch.setattr('builtins.input', lambda prompt: 'y')
        with pytest.raises(CommandError, match='Cancelled'):
            call_command('clean_uploads', '--delete')
        assert unused_file.exists()

    def test_delete_keeps_recent_files(self, used_file, unused_file):
        os.utime(unused_file)
        call_command('clean_uploads', '--delete')
        assert unused_file.exists()

    def test_delete_keeps_file_that_came_into_use(
        self, used_file, unused_file, ce_with_file, monkeypatch,
    ):
        def link_then_confirm(prompt):
            ContinuingEducationRecord.objects.filter(pk=ce_with_file.pk).update(
                certificate_file='ce_certificates/unused.pdf',
            )
            return 'delete'

        monkeypatch.setattr('builtins.input', link_then_confirm)
        call_command('clean_uploads', '--delete')
        assert unused_file.exists()

    def test_delete_stops_when_no_record_has_a_file(self, db, unused_file, monkeypatch):
        with pytest.raises(CommandError, match='wrong database'):
            call_command('clean_uploads', '--delete')
        assert unused_file.exists()
        monkeypatch.setattr('builtins.input', lambda prompt: 'delete')
        call_command('clean_uploads', '--delete', '--allow-all')
        assert not unused_file.exists()

    def test_fix_permissions(self, media_root, used_file):
        used_file.chmod(0o644)
        used_file.parent.chmod(0o755)
        call_command('clean_uploads', '--fix-permissions')
        assert used_file.stat().st_mode & 0o777 == 0o600
        assert used_file.parent.stat().st_mode & 0o777 == 0o700
        assert used_file.exists()

    def test_handles_missing_upload_folder(self, db, media_root, capsys):
        call_command('clean_uploads', '--fix-permissions')
        assert 'Files on disk:           0' in capsys.readouterr().out


@pytest.fixture
def cert_with_file(media_root, record):
    record.certificate_file = SimpleUploadedFile('vendor.pdf', b'%PDF-1.4 vendor')
    record.save()
    return record


def cert_form_data(record, **extra):
    return {
        'cert_id_fk': record.cert_id_fk_id,
        'cert_number': 'SEC-001',
        'eff_date': '2026-01-15',
        **extra,
    }


class VendorCertificateTests:
    def test_add_with_file(self, client, user, certification, media_root):
        client.force_login(user)
        client.post(reverse('skillflow:cert-add'), {
            'cert_id_fk': certification.pk,
            'eff_date': '2026-01-15',
            'certificate_file': SimpleUploadedFile('vendor.png', b'image'),
        })
        saved = CertificationRecord.objects.get(user=user)
        assert saved.certificate_file.name.startswith('certifications/')
        assert (media_root / saved.certificate_file.name).read_bytes() == b'image'

    def test_owner_can_view(self, client, user, cert_with_file):
        client.force_login(user)
        response = client.get(reverse('skillflow:cert-certificate', args=[cert_with_file.pk]))
        assert b''.join(response.streaming_content) == b'%PDF-1.4 vendor'
        assert response['Content-Type'] == 'application/pdf'
        assert response['Content-Disposition'].startswith('inline')
        assert response['Cache-Control'] == 'private, no-store'

    def test_other_users_staff_and_anonymous_visitors_are_refused(
        self, client, other_user, admin_user, cert_with_file,
    ):
        url = reverse('skillflow:cert-certificate', args=[cert_with_file.pk])
        assert client.get(url).status_code == 302
        for refused in (other_user, admin_user):
            client.force_login(refused)
            assert client.get(url).status_code == 404

    def test_other_users_cannot_replace_or_delete(
        self, client, other_user, media_root, cert_with_file, django_capture_on_commit_callbacks,
    ):
        client.force_login(other_user)
        url = reverse('skillflow:cert-edit', args=[cert_with_file.pk])
        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(
                url, cert_form_data(cert_with_file, **{'certificate_file-clear': 'on'}),
            )
        assert response.status_code == 404
        assert (media_root / cert_with_file.certificate_file.name).exists()

    def test_view_without_file_is_404(self, client, user, record):
        client.force_login(user)
        response = client.get(reverse('skillflow:cert-certificate', args=[record.pk]))
        assert response.status_code == 404

    @pytest.mark.parametrize('replace', [True, False])
    def test_replace_or_delete_removes_old_file(
        self, client, user, media_root, cert_with_file, replace,
        django_capture_on_commit_callbacks,
    ):
        old_path = media_root / cert_with_file.certificate_file.name
        extra = (
            {'certificate_file': SimpleUploadedFile('new.jpg', b'new')}
            if replace else {'certificate_file-clear': 'on'}
        )
        client.force_login(user)
        with django_capture_on_commit_callbacks(execute=True):
            client.post(
                reverse('skillflow:cert-edit', args=[cert_with_file.pk]),
                cert_form_data(cert_with_file, **extra),
            )
        cert_with_file.refresh_from_db()
        assert not old_path.exists()
        assert bool(cert_with_file.certificate_file) is replace

    def test_editing_other_fields_keeps_file(
        self, client, user, media_root, cert_with_file, django_capture_on_commit_callbacks,
    ):
        client.force_login(user)
        with django_capture_on_commit_callbacks(execute=True):
            client.post(
                reverse('skillflow:cert-edit', args=[cert_with_file.pk]),
                cert_form_data(cert_with_file, cert_number='NEW-1'),
            )
        cert_with_file.refresh_from_db()
        assert cert_with_file.cert_number == 'NEW-1'
        assert (media_root / cert_with_file.certificate_file.name).exists()

    def test_removing_certification_removes_file(
        self, client, user, media_root, cert_with_file, django_capture_on_commit_callbacks,
    ):
        path = media_root / cert_with_file.certificate_file.name
        client.force_login(user)
        with django_capture_on_commit_callbacks(execute=True):
            client.post(reverse('skillflow:cert-delete', args=[cert_with_file.pk]))
        assert not path.exists()

    def test_rejects_unsafe_type(self, record):
        form = CertificationRecordForm(
            cert_form_data(record),
            {'certificate_file': SimpleUploadedFile('vendor.svg', b'<svg/>')},
        )
        assert 'certificate_file' in form.errors

    def test_pages_offer_file_actions(self, client, user, cert_with_file):
        client.force_login(user)
        view_url = reverse('skillflow:cert-certificate', args=[cert_with_file.pk])
        detail = client.get(reverse('skillflow:cert-detail', args=[cert_with_file.pk]))
        edit = client.get(reverse('skillflow:cert-edit', args=[cert_with_file.pk]))
        for content in (detail.content.decode(), edit.content.decode()):
            assert view_url in content
            assert '/media/' not in content
        assert 'multipart/form-data' in edit.content.decode()
        assert 'Delete this file' in edit.content.decode()

    def test_admin_does_not_expose_file(self, client, admin_user, cert_with_file):
        client.force_login(admin_user)
        response = client.get(
            reverse('admin:skillflow_certificationrecord_change', args=[cert_with_file.pk])
        )
        assert response.status_code == 200
        assert 'certificate_file' not in response.content.decode()

    def test_cleanup_command_covers_vendor_certificates(
        self, media_root, cert_with_file, monkeypatch,
    ):
        used = media_root / cert_with_file.certificate_file.name
        unused = used.with_name('unused.pdf')
        unused.write_bytes(b'unused')
        os.utime(used, (0, 0))
        os.utime(unused, (0, 0))
        monkeypatch.setattr('builtins.input', lambda prompt: 'delete')
        call_command('clean_uploads', '--delete')
        assert used.exists()
        assert not unused.exists()
