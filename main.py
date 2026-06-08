from ai_subtitle_translator.admin_app import main as admin_main
from ai_subtitle_translator.app import main as user_main

if __name__ == '__main__':
    import sys

    if '--admin' in sys.argv:
        raise SystemExit(admin_main())
    raise SystemExit(user_main())
