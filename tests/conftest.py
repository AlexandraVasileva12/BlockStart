import os

# тесты окна работают без монитора
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# в режиме без монитора Qt сам не находит шрифты Windows
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
