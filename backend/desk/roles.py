APPLICANT = 'Заявитель'
WORKER = 'Исполнитель'
ADMIN = 'Администратор'

def role(user):
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser or user.groups.filter(name=ADMIN).exists():
        return ADMIN
    if user.groups.filter(name=WORKER).exists():
        return WORKER
    if user.groups.filter(name=APPLICANT).exists():
        return APPLICANT
    return None
