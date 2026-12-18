from django.db import migrations

ROLE_GROUP_NAMES = (
    "Review platform user",
    "Review platform administrator",
)


def add_role_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    for name in ROLE_GROUP_NAMES:
        Group.objects.get_or_create(name=name)


def remove_role_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=ROLE_GROUP_NAMES).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("account", "0005_serviceaccount_created_by"),
    ]

    operations = [
        migrations.RunPython(add_role_groups, remove_role_groups),
    ]
