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
from dataclasses import dataclass
from pathlib import Path

from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.urls import reverse

from .models import CertificationRecord, ContinuingEducationRecord

# Types browsers can display without running scripts. Do not add HTML or SVG.
SAFE_CERTIFICATE_EXTENSIONS = {'.pdf', '.png', '.jpg', '.jpeg'}
MAX_CERTIFICATE_SIZE_MB = 10
CERTIFICATE_HELP_TEXT = f'PDF, PNG, or JPEG, up to {MAX_CERTIFICATE_SIZE_MB} MB.'


@dataclass
class PrivateFileLink:
    name: str
    url: str

    def __str__(self):
        return self.name


class PrivateFileInput(forms.ClearableFileInput):
    """Links to an ownership-checked view instead of the file's media URL."""

    input_text = 'Replace with'
    clear_checkbox_label = 'Delete this file'

    def __init__(self, url_name):
        super().__init__(attrs={'accept': ','.join(sorted(SAFE_CERTIFICATE_EXTENSIONS))})
        self.url_name = url_name

    def format_value(self, value):
        if self.is_initial(value):
            return PrivateFileLink(
                name=Path(value.name).name,
                url=reverse(self.url_name, args=[value.instance.pk]),
            )
        return None


class CertificateFileMixin:
    """Checks the type and size of newly uploaded certificates."""

    def clean_certificate_file(self):
        upload = self.cleaned_data['certificate_file']
        # Only check new uploads, so records with older files can still be edited.
        if isinstance(upload, UploadedFile):
            if Path(upload.name).suffix.lower() not in SAFE_CERTIFICATE_EXTENSIONS:
                raise forms.ValidationError('Upload a PDF, PNG, or JPEG file.')
            if upload.size > MAX_CERTIFICATE_SIZE_MB * 1024 * 1024:
                raise forms.ValidationError(
                    f'The file must be {MAX_CERTIFICATE_SIZE_MB} MB or smaller.'
                )
        return upload


class CertificationRecordForm(CertificateFileMixin, forms.ModelForm):
    class Meta:
        model = CertificationRecord
        fields = ['cert_id_fk', 'cert_number', 'eff_date', 'certificate_file']
        help_texts = {'certificate_file': CERTIFICATE_HELP_TEXT}
        widgets = {
            'eff_date': forms.DateInput(attrs={'type': 'date'}),
            'certificate_file': PrivateFileInput('skillflow:cert-certificate'),
        }


class ContinuingEducationRecordForm(CertificateFileMixin, forms.ModelForm):
    class Meta:
        model = ContinuingEducationRecord
        fields = ['title', 'presenter', 'date', 'hours', 'certificate_file', 'applicable_certs']
        help_texts = {'certificate_file': CERTIFICATE_HELP_TEXT}
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'certificate_file': PrivateFileInput('skillflow:ce-certificate'),
            'applicable_certs': forms.CheckboxSelectMultiple(),
        }
