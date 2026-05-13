#!/bin/bash
# Quick setup script for Django trading platform

echo "🚀 Django Trading Platform - Setup Script"
echo "=========================================="

# Create virtual environment
echo "📦 Creating virtual environment..."
python -m venv .venv

# Activate virtual environment
echo "✅ Activating virtual environment..."
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" ]]; then
    .venv\Scripts\activate
else
    source .venv/bin/activate
fi

# Install dependencies
echo "📥 Installing dependencies..."
pip install -r requirements_django.txt

# Create env file
echo "⚙️  Setting up .env file..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "📝 Created .env file - edit it with your broker credentials (optional for sandbox)"
else
    echo "✅ .env already exists"
fi

# Run migrations
echo "🗄️  Running database migrations..."
python manage.py makemigrations
python manage.py migrate

# Create superuser
echo "👤 Create superuser for admin panel..."
python manage.py createsuperuser

# Note: Add symbols via admin panel or API when connecting real broker

echo ""
echo "=========================================="
echo "✅ Setup complete!"
echo ""
echo "🚀 Start the server:"
echo "   python manage.py runserver"
echo ""
echo "📖 Access:"
echo "   Admin: http://localhost:8000/admin"
echo "   API Docs: http://localhost:8000/api/docs/"
echo ""
