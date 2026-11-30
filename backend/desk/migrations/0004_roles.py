from django.db import migrations

def setup(apps, schema_editor):
    Group=apps.get_model('auth','Group')
    User=apps.get_model('auth','User')
    groups={name:Group.objects.get_or_create(name=name)[0] for name in ['Заявитель','Исполнитель','Администратор']}
    for username, name in [('applicant','Заявитель'),('worker','Исполнитель'),('admin','Администратор')]:
        for user in User.objects.filter(username=username): user.groups.add(groups[name])

def reverse(apps, schema_editor):
    pass

class Migration(migrations.Migration):
    dependencies=[('desk','0003_ticketevent_kind_ticketevent_new_assignee_and_more'),('auth','0012_alter_user_first_name_max_length')]
    operations=[migrations.RunPython(setup,reverse)]
