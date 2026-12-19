from django.db import migrations


def create_caretaker_group(apps, schema_editor):
    group = apps.get_model('auth', 'Group')
    group.objects.using(schema_editor.connection.alias).get_or_create(name='Смотрители')


class Migration(migrations.Migration):
    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
        ('employees', '0004_employee_hired_on'),
    ]

    operations = [migrations.RunPython(create_caretaker_group, migrations.RunPython.noop)]
