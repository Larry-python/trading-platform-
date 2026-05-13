@echo off
REM Quick setup script for Django trading platform (Windows)

echo 🚀 Django Trading Platform - Setup Script (Windows)
echo =================================================

REM Create virtual environment
echo 📦 Creating virtual environment...
python -m venv .venv

REM Activate virtual environment
echo ✅ Activating virtual environment...
call .venv\Scripts\activate.bat

REM Install dependencies
echo 📥 Installing dependencies...
pip install -r requirements_django.txt

REM Create env file
echo ⚙️  Setting up .env file...
if not exist .env (
    copy .env.example .env
    echo 📝 Created .env file - edit it with your broker credentials (optional for sandbox)
) else (
    echo ✅ .env already exists
)

REM Run migrations
echo 🗄️  Running database migrations...
python manage.py makemigrations
python manage.py migrate

REM Create superuser
echo 👤 Create superuser for admin panel...
python manage.py createsuperuser

REM Note: Add symbols via admin panel or API when connecting real broker

echo.
echo =================================================
echo ✅ Setup complete!
echo.
echo 🚀 Start the server:
echo    python manage.py runserver
echo.
echo 📖 Access:
echo    Admin: http://localhost:8000/admin
echo    API Docs: http://localhost:8000/api/docs/
echo.
pause
