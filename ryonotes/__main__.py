import sys

if "--capture" in sys.argv:
    from .capture import main
else:
    from .app import main

raise SystemExit(main())
