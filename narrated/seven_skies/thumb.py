"""Thumbnail: a tiny person against 55 Cancri e's sun, with ours beside it at the same scale."""
import sys
from .plan import *
def make(seed=2, F=1420, HY=815, el=12.6, az=13.5, px=(2.75, 13.), size=(1280, 720)):
    def fx(s):
        s["suns"][0][0:3] = D(az, el); s["suns"][0][4:7] = (1.9, .92, .30); s["amb"] = s["amb"]*.22; s["S"][0:3] *= .6
    o = world("C", F, HY, 0, person=px, seed=seed, fx=fx, bloom=.12)(.4, 2., 5., 3)
    im, d = layer(); r = math.tan(rad(SUN/2))*F; x, y = 330, 430
    d.ellipse((x-r, y-r, x+r, y+r), fill=(255, 250, 235, 255)); f1 = font(112, "ExtraBold")
    d.text((x, y-120), "OUR SUN", font=f1, fill=WHITE, anchor="mm"); d.line((x, y-58, x, y-r-14), fill=(255, 255, 255, 235), width=7)
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ImageDraw.Draw(g).ellipse((x-r*2.6, y-r*2.6, x+r*2.6, y+r*2.6), fill=(255, 226, 170, 190)); o = blend(o, np.asarray(g.filter(ImageFilter.GaussianBlur(12)), np.float32))
    o = blend(o, np.asarray(shadowed(im, 12, .75), np.float32))
    im, d = layer(); X, Y = dir_px(D(az, el), F, HY, 0); d.text((X, Y-60), "THIS SUN", font=font(150, "ExtraBold"), fill=(74, 28, 6, 255), anchor="mm"); o = blend(o, np.asarray(im, np.float32))
    return cv2.resize(o.clip(0, 255).astype(np.uint8), size, interpolation=cv2.INTER_AREA)
if __name__ == "__main__": Image.fromarray(make()).save(sys.argv[1], quality=94)
