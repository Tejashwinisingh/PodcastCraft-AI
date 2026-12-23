"""Sparse pose changes for the supplied 2-D classroom artwork.

Motion is a short gesture that starts and stops with speech, plus a
slow breath. Listening holds a resting pose except for an occasional
nod. This is a mesh deformation of the illustration, not a 3-D rig.
"""
import math
from PIL import Image, ImageOps

# Pose anchors in the original untrimmed uploaded PNGs.
RIGS = {
    'alex': {'bbox':(7,0,244,500), 'neck':(116,125), 'pelvis':(125,267),
             'elbow':(34,183), 'brows':((99,52),(134,49)), 'phase':0.15},
    'sarah': {'bbox':(7,0,278,499), 'neck':(110,124), 'pelvis':(111,261),
              'elbow':(190,170), 'brows':((86,51),(123,47)), 'phase':0.85},
}


def smooth(a,b,x):
    z = max(0.,min(1.,(x-a)/(b-a)))
    return z*z*(3-2*z)


def rotate_inverse(x,y,cx,cy,angle):
    c,s = math.cos(angle),math.sin(angle)
    dx,dy=x-cx,y-cy
    return cx+c*dx+s*dy,cy-s*dx+c*dy


def _openness(active, speech):
    if not active:
        return 0.0
    if isinstance(speech, (tuple, list)) and speech:
        vertical = float(speech[0])
        return max(0.0, min(1.0, (vertical - 0.12) / 1.73))
    try:
        return max(0.0, min(1.0, float(speech)))
    except (TypeError, ValueError):
        return 0.0


def _arc(t, period, width):
    """One smooth rise and fall, then silence until the next window."""
    local = t % period
    if local >= width or width <= 0:
        return 0.0
    return math.sin(math.pi * local / width)


def animate_pose(character, name, active, t, speech=0.0):
    """Return a padded RGBA frame. Feet stay on the original baseline."""
    name=str(name).lower()
    rig=RIGS.get(name)
    if rig is None:
        return character
    t=float(t)
    phase=rig['phase']
    openness=_openness(active, speech)
    # About four breaths per ten seconds. Small enough to read as breathing.
    breath=1.15*math.sin(1.35*t+phase)
    if active and openness > 0.18:
        # One forearm and head gesture, then a hold. Not a looping sway.
        gesture=_arc(t+phase, 1.75, 0.46) * (0.35+0.65*openness)
        nod=0.028*gesture
        roll=math.radians(4.2)*gesture*(1 if name=='sarah' else -1)
        arm=math.radians(16)*gesture*(1 if name=='sarah' else -1)
        sway=3.4*gesture
        brow=0.35+2.4*openness
        yaw=1.0-0.035*openness
    else:
        gesture=0.0
        nod=0.012*_arc(t+phase, 6.4, 0.34)
        roll=0.0
        arm=0.0
        sway=0.0
        brow=0.15
        yaw=1.0
    x0,y0,x1,y1=rig['bbox']
    sx=character.width/(x1-x0); sy=character.height/(y1-y0)
    pad_x=math.ceil(30*sx); pad_top=math.ceil(16*sy)
    canvas=ImageOps.expand(character.convert('RGBA'),border=(pad_x,pad_top,pad_x,0),fill=(0,0,0,0))
    nx,ny=rig['neck']; px,py=rig['pelvis']; ex,ey=rig['elbow']

    def mapping(u,v):
        x=(u-pad_x)/sx+x0; y=(v-pad_top)/sy+y0
        upper=1-smooth(205,365,y)
        torso=upper*(0.65+0.35*smooth(75,150,y))
        x-=sway*upper
        y-=breath*torso
        if name=='alex':
            arm_weight=(1-smooth(45,64,x))*smooth(57,82,y)*(1-smooth(175,212,y))
        else:
            arm_weight=smooth(167,212,x)*smooth(87,111,y)*(1-smooth(163,205,y))
        if arm_weight>0 and arm:
            x,y=rotate_inverse(x,y,ex,ey,arm*arm_weight)
        if name=='alex':
            hw=smooth(50,66,x)*(1-smooth(151,175,x))*(1-smooth(109,151,y))
        else:
            hw=(1-smooth(148,180,x))*(1-smooth(112,171,y))
        if hw>0 and (roll or nod or yaw!=1):
            x,y=rotate_inverse(x,y,nx,ny,roll*hw)
            x=nx+(x-nx)/(1+(yaw-1)*hw)
            y=ny+(y-ny)/(1+nod*hw)
        for bx,by in rig['brows']:
            bxw=max(0,1-((x-bx)/15)**2)**2
            byw=max(0,1-((y-by)/9)**2)**2
            y+=brow*bxw*byw
        return (x-x0)*sx+pad_x,(y-y0)*sy+pad_top

    def axis_points(limit,extra=()):
        return sorted(set([0,limit,*range(0,limit,9),*(int(x) for x in extra if 0<x<limit)]))
    xs=axis_points(canvas.width)
    ys=axis_points(canvas.height,range(pad_top+round(35*sy),pad_top+round(85*sy),3))
    vertices={(x,y):mapping(x,y) for x in xs for y in ys}
    mesh=[]
    for l,r in zip(xs,xs[1:]):
        for u,d in zip(ys,ys[1:]):
            quad=tuple(v for point in ((l,u),(l,d),(r,d),(r,u)) for v in vertices[point])
            mesh.append(((l,u,r,d),quad))
    return canvas.transform(canvas.size,Image.Transform.MESH,mesh,
                            resample=Image.Resampling.BILINEAR,fillcolor=(0,0,0,0))
