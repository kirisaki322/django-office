# Учёт сотрудников и рабочих мест

Учебный проект на Django. Приложение `workplaces` хранит рабочие места с уникальным кодом, офисом и кабинетом. Приложение `employees` хранит ФИО, рабочую почту и должность сотрудника. Рабочее место можно указать позже. Если место удалить, запись о сотруднике сохранится.

Оба приложения зарегистрированы в `office_config/settings.py` в списке `INSTALLED_APPS`. Начальные миграции приложены. Django создаёт локальную базу SQLite при применении миграций.

## Запуск в Windows

Если Django уже установлен в `D:\Django`, выполните в каталоге проекта следующие команды.

```powershell
& 'D:\Django\Scripts\python.exe' manage.py migrate
& 'D:\Django\Scripts\python.exe' manage.py createsuperuser
& 'D:\Django\Scripts\python.exe' manage.py runserver
```

Для нового окружения установите зависимости из файла `requirements.txt`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

Откройте [админ-панель](http://127.0.0.1:8000/admin/) и войдите под созданной учётной записью. Добавьте рабочее место, затем создайте сотрудника и выберите это место в форме.
