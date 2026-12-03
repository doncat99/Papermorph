"""Rebuild camera teaching references: uv run --with pillow python build.py."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
SIZE = (900, 600)
GREEN = '#176b51'
PAPER = '#f3f7f3'

def source(name):
    return Image.open(ROOT / 'source' / f'{name}.webp').convert('RGB')

def crop(image, box):
    return image.crop(box).resize(SIZE, Image.Resampling.LANCZOS)

def save(name, image):
    assert image.size == SIZE
    image.save(ROOT / f'{name}.webp', quality=90, method=6)

def text(draw, xy, label, size=32, fill=GREEN):
    draw.text(xy, label, font=ImageFont.load_default(size=size), fill=fill, anchor='mm')

def panel(image, frame, box):
    x0, y0, x1, y1 = box
    image.paste(frame.resize((x1-x0, y1-y0), Image.Resampling.LANCZOS), (x0, y0))
    ImageDraw.Draw(image).rectangle(box, outline='#fffaf1', width=5)

def sequence(frames, kind):
    """Render transition examples as a readable storyboard, not a tiny montage."""
    image = Image.new('RGB', SIZE, PAPER)
    draw = ImageDraw.Draw(image)

    if kind in ('cut', 'match'):
        # Two large frames make the actual change legible at card size.
        boxes = [(46, 30, 396, 450), (504, 30, 854, 450)]
        panel(image, frames[0], boxes[0]); panel(image, frames[1], boxes[1])
        text(draw, (221, 18), 'A', 30)
        text(draw, (679, 18), 'B', 30)
        if kind == 'cut':
            # A cut is a hard boundary: no third frame and no blended interval.
            draw.line((450, 27, 450, 453), fill=GREEN, width=7)
            draw.rounded_rectangle((45, 485, 435, 503), radius=8, fill=GREEN)
            draw.rounded_rectangle((465, 485, 855, 503), radius=8, fill='#bc7440')
            draw.line((435, 494, 465, 494), fill='#263b32', width=4)
        else:
            # Match cut: same actor, pot and pose occupy the same coordinates.
            pot_y = 208
            draw.line((396, pot_y, 504, pot_y), fill='#bc7440', width=4)
            for cx in (221, 679):
                draw.ellipse((cx-38, pot_y-24, cx+38, pot_y+24), outline='#fffaf1', width=9)
                draw.ellipse((cx-38, pot_y-24, cx+38, pot_y+24), outline=GREEN, width=3)
            draw.rounded_rectangle((45, 485, 435, 503), radius=8, fill=GREEN)
            draw.rounded_rectangle((465, 485, 855, 503), radius=8, fill='#bc7440')
    else:
        boxes = [(18, 100, 294, 430), (312, 100, 588, 430), (606, 100, 882, 430)]
        for box, frame in zip(boxes, frames):
            panel(image, frame, box)
        for index, box in enumerate(boxes):
            text(draw, ((box[0]+box[2])//2, 58), f'0{index+1}', 30)
        if kind == 'hold':
            # Repeated identical frames with a continuous bar mean no cut yet.
            draw.rounded_rectangle((46, 480, 854, 499), radius=8, fill=GREEN)
            for x, label in [(46, '0 s'), (450, '2 s'), (854, '4 s')]:
                text(draw, (x, 548), label, 26)
        else:
            # A true dissolve contains a mixed middle frame and a gradual bar.
            draw.rounded_rectangle((46, 480, 393, 499), radius=8, fill=GREEN)
            draw.rounded_rectangle((507, 480, 854, 499), radius=8, fill='#bc7440')
            for x in range(385, 516):
                mix=(x-385)/131
                color=tuple(round(a*(1-mix)+b*mix) for a,b in zip((23,107,81),(188,116,64)))
                draw.line((x,475,x,504),fill=color,width=1)
            for x, label in [(155, 'A'), (450, 'A + B'), (744, 'B')]:
                text(draw, (x, 548), label, 26)
    return image

if __name__ == '__main__':
    garden = source('garden')
    indoor = source('room')
    assert garden.size == indoor.size == (1536,1024)
    # Reuse the exact actor pixels: generation must not change identity at a cut.
    mask = Image.new('L', garden.size, 0)
    outline = [(766,168),(740,170),(725,184),(716,207),(709,221),(715,252),
        (732,275),(733,284),(697,297),(674,317),(659,352),(642,409),(646,437),
        (672,459),(686,457),(688,535),(693,543),(692,880),(706,898),(691,919),
        (685,941),(689,950),(723,958),(748,950),(751,932),(745,901),(758,598),
        (770,598),(780,899),(781,925),(794,944),(823,954),(858,950),(858,936),
        (838,907),(844,891),(847,539),(860,529),(852,461),(871,453),(884,425),
        (878,390),(862,342),(848,318),(823,303),(793,285),(792,273),(807,254),
        (818,228),(806,200),(797,179),(782,169)]
    ImageDraw.Draw(mask).polygon(outline,fill=255)

    wide = crop(garden,(0,0,1536,1024))
    save('camera-wide',wide)
    save('camera-medium-wide',crop(garden,(288,130,1248,770)))
    save('camera-medium',crop(garden,(408,140,1128,620)))
    save('camera-close',crop(garden,(603,155,933,375)))
    save('camera-overhead',source('overhead').resize(SIZE,Image.Resampling.LANCZOS))
    # Identical portrait windows preserve character and pot position at the cut.
    a=garden.crop((470,120,1050,814)).resize((276,330),Image.Resampling.LANCZOS)
    b=indoor.resize((276,330),Image.Resampling.LANCZOS)
    actor_mask=mask.crop((470,120,1050,814)).resize((276,330),Image.Resampling.LANCZOS)
    b.paste(a,(0,0),actor_mask)
    save('transition-cut',sequence([a,b],'cut'))
    save('transition-dissolve',sequence([a,Image.blend(a,b,.5),b],'dissolve'))
    save('transition-match',sequence([a,b],'match'))
    save('transition-hold',sequence([a,a,a],'hold'))
    for percent in (80,70):
        img=wide.copy().convert('RGBA')
        shade=Image.new('RGBA',SIZE,(20,42,32,125))
        d=ImageDraw.Draw(shade)
        mx=SIZE[0]*(100-percent)//200; my=SIZE[1]*(100-percent)//200
        box=(mx,my,SIZE[0]-mx,SIZE[1]-my)
        d.rectangle(box,fill=(0,0,0,0))
        img=Image.alpha_composite(img,shade).convert('RGB'); d=ImageDraw.Draw(img)
        d.rectangle(box,outline='#fffaf1',width=7)
        d.rectangle((mx+5,my+5,SIZE[0]-mx-5,SIZE[1]-my-5),outline=GREEN,width=3)
        d.rounded_rectangle((mx+14,my+14,mx+139,my+65),radius=8,fill=GREEN)
        text(d,(mx+76,my+40),f'{percent}%',32,'white')
        save(f'safe-{percent}',img)
    img=wide.copy();d=ImageDraw.Draw(img)
    d.rectangle((0,480,900,600),fill='#193e32')
    d.line((0,480,900,480),fill='#fffaf1',width=4)
    # Two subtitle lines, not real text tied to a particular story or locale.
    d.rounded_rectangle((235,517,665,528),radius=5,fill='#fffaf1')
    d.rounded_rectangle((285,549,615,560),radius=5,fill='#fffaf1')
    text(d,(825,540),'20%',30,'white')
    save('safe-captions',img)
