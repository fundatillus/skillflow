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
"""Find, and optionally delete, uploaded certificates that no record uses."""
import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from skillflow.models import CertificationRecord, ContinuingEducationRecord

MODELS = [CertificationRecord, ContinuingEducationRecord]

# An upload reaches the disk just before its record is saved, so recent files
# may belong to a record that doesn't exist yet.
MIN_AGE_SECONDS = 24 * 60 * 60


class Command(BaseCommand):
    help = (
        'List uploaded certificates that no record uses. '
        'Nothing is changed unless --delete or --fix-permissions is given.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--delete', action='store_true',
            help='Permanently delete the listed files, after asking for confirmation.',
        )
        parser.add_argument(
            '--fix-permissions', action='store_true',
            help="Make remaining uploads readable only by the app's system user.",
        )
        parser.add_argument(
            '--allow-all', action='store_true',
            help='Allow --delete even when no record has a file.',
        )

    def handle(self, *args, **options):
        media_root = Path(settings.MEDIA_ROOT)
        upload_dirs = [
            media_root / model._meta.get_field('certificate_file').upload_to for model in MODELS
        ]
        db = connection.settings_dict
        self.stdout.write(f"Database: {connection.vendor} ({db['NAME']})")
        self.stdout.write(f"Uploads:  {', '.join(map(str, upload_dirs))}\n\n")

        # List the disk before the database, so a file added in between is never
        # mistaken for an unused one.
        files = {
            path.relative_to(media_root).as_posix(): path
            for upload_dir in upload_dirs
            for path in sorted(upload_dir.rglob('*'))
            if path.is_file() and not path.is_symlink()
        }
        in_use = self.names_in_use()
        unused = {name: path for name, path in files.items() if name not in in_use}
        cutoff = time.time() - MIN_AGE_SECONDS
        old = {name: path for name, path in unused.items() if path.stat().st_mtime < cutoff}

        for name, path in old.items():
            self.stdout.write(f'  {name} ({path.stat().st_size:,} bytes)')
        self.stdout.write(f'Files on disk:           {len(files)}')
        self.stdout.write(f'Unused files:            {len(old)}')
        self.stdout.write(f'Unused, under 24h old:   {len(unused) - len(old)} (always kept)')
        self.stdout.write(f'Records missing a file:  {len(in_use - files.keys())}')

        if options['delete'] and old:
            self.delete(old, in_use, options['allow_all'])
        if options['fix_permissions']:
            self.fix_permissions(media_root, upload_dirs, files)
        if not options['delete'] and not options['fix_permissions']:
            self.stdout.write('\nReport only: nothing was changed.')

    def names_in_use(self):
        return {
            name
            for model in MODELS
            for name in model.objects.values_list('certificate_file', flat=True)
            if name
        }

    def delete(self, old, in_use, allow_all):
        if not in_use and not allow_all:
            raise CommandError(
                'No record has a file, so every upload looks unused. This can mean the '
                'command is using the wrong database. Check the database shown above, then '
                'add --allow-all if it is correct. Nothing was deleted.'
            )
        answer = input(f"\nPermanently delete {len(old)} file(s)? Type 'delete' to confirm: ")
        if answer.strip() != 'delete':
            raise CommandError('Cancelled. Nothing was deleted.')
        # Check again, in case records changed while waiting for the answer.
        in_use = self.names_in_use()
        deleted = 0
        for name, path in old.items():
            if name not in in_use:
                path.unlink(missing_ok=True)
                deleted += 1
        self.stdout.write(self.style.SUCCESS(f'Deleted {deleted} file(s).'))

    def fix_permissions(self, media_root, upload_dirs, files):
        remaining = [path for path in files.values() if path.exists()]
        for path in remaining:
            path.chmod(settings.FILE_UPLOAD_PERMISSIONS)
        folders = [
            path
            for upload_dir in upload_dirs
            for path in upload_dir.rglob('*')
            if path.is_dir() and not path.is_symlink()
        ]
        for folder in [media_root, *upload_dirs, *folders]:
            if folder.exists():
                folder.chmod(settings.FILE_UPLOAD_DIRECTORY_PERMISSIONS)
        self.stdout.write(self.style.SUCCESS(f'Restricted permissions on {len(remaining)} file(s).'))
