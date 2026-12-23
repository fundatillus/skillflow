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
"""Remove uploaded certificates from disk once no record refers to them."""
from functools import partial

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import CertificationRecord, ContinuingEducationRecord


def _delete_file(model, name):
    storage = model._meta.get_field('certificate_file').storage
    # Wait for the commit, so a rollback never leaves a record without its file.
    transaction.on_commit(partial(storage.delete, name), robust=True)


@receiver(pre_save, sender=CertificationRecord)
@receiver(pre_save, sender=ContinuingEducationRecord)
def remember_previous_file(sender, instance, **kwargs):
    instance._previous_file = sender.objects.filter(
        pk=instance.pk
    ).values_list('certificate_file', flat=True).first()


@receiver(post_save, sender=CertificationRecord)
@receiver(post_save, sender=ContinuingEducationRecord)
def delete_replaced_file(sender, instance, **kwargs):
    previous = instance._previous_file
    if previous and previous != instance.certificate_file.name:
        _delete_file(sender, previous)


@receiver(post_delete, sender=CertificationRecord)
@receiver(post_delete, sender=ContinuingEducationRecord)
def delete_orphaned_file(sender, instance, **kwargs):
    if instance.certificate_file:
        _delete_file(sender, instance.certificate_file.name)
