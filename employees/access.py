CARETAKER_GROUP = 'Смотрители'


def can_manage_employees(user):
    return user.is_authenticated and user.is_active and user.is_superuser


def can_move_employees(user):
    return can_manage_employees(user) or (
        user.is_authenticated and user.is_active and user.groups.filter(name=CARETAKER_GROUP).exists()
    )
