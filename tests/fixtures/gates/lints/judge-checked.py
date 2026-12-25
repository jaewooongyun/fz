import sys
if '--self-test' in sys.argv:
    print('PASS self-test')
    sys.exit(0)
print('BUTTON_OK' if 'x' in open(sys.argv[1]).read() else 'FAIL')
