"""Точка входа: uvicorn scheduler.main:app"""
from scheduler.api.app import create_app

app = create_app()
