cd AirControl
pip install -r requirements.txt
python main.py                 # BOTH mode: laptop + mobile
python main.py --mode laptop   # laptop-only, no WebSocket server at all
python main.py --mode mobile   # phone-only, gestures never touch the OS
