Christmas hero background (used only when APP_THEME=christmas, i.e. the dev environment)

Put ONE of these files in this folder:
  hero.jpg / hero.jpeg / hero.webp / hero.png   - a photo (wide, at least 1920 px; 2560 px is ideal)
  hero.mp4 / hero.webm                           - a short looping video (muted); a hero.jpg next to it is used as the poster

Optional: santa.png (or santa.webp) - a cut-out of Santa's sleigh and reindeer with a TRANSPARENT
background, facing right. It flies across the sky with a sparkle trail.

Use an image you own or one with a licence that allows use on a website
(for example a photo or video from Unsplash or Pexels, or one you made).

Then rebuild and redeploy:  ./scripts/setup-cluster.sh dev
