"""Generate Zeno's original static engineering study; no external artwork."""
import math
from pathlib import Path


def project(x, y, z):
    # Orthographic oblique view of a faceted toroidal assembly.
    return 200 + x * .88 + z * .33, 160 + y * .91 - z * .41


def point(radius, tube, theta, phi):
    radial = radius + tube * math.cos(phi)
    return project(radial * math.cos(theta), radial * math.sin(theta), tube * math.sin(phi))


def path(points, close=False):
    return 'M' + ' L'.join(f'{x:.2f},{y:.2f}' for x, y in points) + (' Z' if close else '')


def build():
    parts=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 330" fill="none">',
           '<defs><radialGradient id="depth"><stop stop-color="#68b9c4" stop-opacity=".13"/><stop offset="1" stop-color="#091018" stop-opacity="0"/></radialGradient></defs>',
           '<ellipse cx="200" cy="162" rx="173" ry="149" fill="url(#depth)"/>',
           '<g stroke="#33505c" stroke-width=".6">',
           '<path d="M15 40V15h28M357 15h28v25M15 280v28h28M357 308h28v-28M200 8v12M200 300v20M3 161h20M377 161h20"/>',
           '<path d="M32 161h336M200 32v258" stroke-dasharray="2 8"/>',
           '<ellipse cx="200" cy="161" rx="156" ry="139" stroke-dasharray="2 9"/></g>']
    # Rear assembly: fine longitudinal and radial copper contours.
    for shell,radius,tube,color in [(0,105,24,'#96613c'),(1,119,15,'#d49a58')]:
        parts.append(f'<g stroke="{color}" stroke-width=".65" opacity="{.45 if shell==0 else .8}">')
        for j in range(12):
            phi=j*math.tau/12
            pts=[point(radius,tube,i*math.tau/120,phi) for i in range(121)]
            parts.append(f'<path d="{path(pts)}"/>')
        for i in range(48):
            theta=i*math.tau/48
            pts=[point(radius,tube,theta,j*math.tau/16) for j in range(17)]
            parts.append(f'<path d="{path(pts)}"/>')
        parts.append('</g>')
    # Machined perimeter segments with deliberate gaps.
    for i in range(16):
        start=i*math.tau/16+.025;end=(i+1)*math.tau/16-.035
        angles=[start+(end-start)*j/7 for j in range(8)]
        pts=[project(136*math.cos(t),136*math.sin(t),0) for t in angles]
        pts += [project(128*math.cos(t),128*math.sin(t),0) for t in reversed(angles)]
        parts.append(f'<path d="{path(pts,True)}" fill="#16232b" stroke="#708895" stroke-width=".65"/>')
    # Inner suspended crystal, faceted by latitude/longitude lines.
    parts.append('<g stroke="#80c1cc" stroke-width=".7">')
    for j in range(1,10):
        phi=math.pi*j/10
        pts=[project(51*math.sin(phi)*math.cos(i*math.tau/24),51*math.cos(phi),51*math.sin(phi)*math.sin(i*math.tau/24)) for i in range(25)]
        parts.append(f'<path d="{path(pts)}" opacity=".55"/>')
    for i in range(12):
        theta=i*math.tau/12
        pts=[project(51*math.sin(j*math.pi/20)*math.cos(theta),51*math.cos(j*math.pi/20),51*math.sin(j*math.pi/20)*math.sin(theta)) for j in range(21)]
        parts.append(f'<path d="{path(pts)}" opacity=".6"/>')
    parts.append('</g>')
    parts += ['<g stroke="#6597a3" stroke-width=".7"><path d="m235 125 54-43h72M154 205l-50 44H34"/><circle cx="235" cy="125" r="2" fill="#94d1db"/><circle cx="154" cy="205" r="2" fill="#d7a76a"/></g>',
              '<g fill="#8aa1ad" font-family="monospace" font-size="6" letter-spacing="1"><text x="290" y="77">COGNITION</text><text x="34" y="260">CONTEXT LAYER</text><text x="30" y="34">Z / 01</text><text x="316" y="296">ASSEMBLY</text></g></svg>']
    output=Path(__file__).resolve().parent.parent/'assets'/'core.svg'
    output.write_text(''.join(parts),encoding='utf-8')
    print(f'Generated {output.name}: {output.stat().st_size} bytes')


if __name__=='__main__':
    build()
