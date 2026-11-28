import os

# тесты окна работают без монитора
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
