import sys
import logging
from gui import MusicRemovalApp

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s │ %(levelname)-7s │ %(name)-12s │ %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
    )
    log = logging.getLogger("main")
    log.info("Audio/Video Cleaner starting...")
    
    app = MusicRemovalApp()
    app.mainloop()

if __name__ == "__main__":
    main()
