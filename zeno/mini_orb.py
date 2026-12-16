"""Small Windows restore button hosted by the existing pywebview UI thread."""
from __future__ import annotations


def install(main):
    import ctypes
    from System.Drawing import Bitmap, Color, Graphics, Pen, Point, Region, Size
    from System.Drawing.Drawing2D import GraphicsPath, LineCap, SmoothingMode
    from System.Windows import Forms

    normal = Forms.FormWindowState.Normal
    minimized = Forms.FormWindowState.Minimized
    previous = main.WindowState
    icon = Forms.Form()
    icon.Text = "Restore Zeno"
    icon.AccessibleName = icon.Text
    icon.FormBorderStyle = getattr(Forms.FormBorderStyle, "None")
    icon.ShowInTaskbar = False
    icon.TopMost = True
    icon.StartPosition = Forms.FormStartPosition.Manual
    icon.Cursor = Forms.Cursors.Hand
    icon.BackColor = Color.FromArgb(4, 12, 27)
    tooltip = Forms.ToolTip()
    tooltip.SetToolTip(icon, "Open Zeno · Drag to move")
    anchor = None
    moved = False
    position = None
    images = []

    def render(size, bright):
        image = Bitmap(size, size)
        graphics = Graphics.FromImage(image)
        graphics.SmoothingMode = SmoothingMode.AntiAlias
        graphics.ScaleTransform(size / 64, size / 64)
        graphics.Clear(icon.BackColor)
        # Soft blue bloom behind a bright, beveled Z and two split orbit lines.
        for radius, alpha in ((27, 29), (21, 40), (15, 54)):
            pen = Pen(Color.FromArgb(alpha, 24, 151, 255), 9.0)
            graphics.DrawEllipse(pen, 32-radius, 32-radius, radius*2, radius*2)
            pen.Dispose()
        for radius, start, sweep, weight, color in (
            (30, 0, 360, 1.2, (78, 164, 217)),
            (25, -55, 136, 2.2, (86, 244, 255)),
            (25, 125, 136, 2.2, (103, 152, 255)),
            (21, 0, 360, 1.0, (42, 114, 161)),
        ):
            pen = Pen(Color.FromArgb(*color), weight + (.8 if bright else 0))
            graphics.DrawArc(pen, 32-radius, 32-radius, radius*2, radius*2, start, sweep)
            pen.Dispose()
        pen = Pen(Color.FromArgb(215, 255, 255), 3.8 if bright else 3.1)
        pen.StartCap = pen.EndCap = LineCap.Round
        graphics.DrawLine(pen, 24, 23, 40, 23)
        graphics.DrawLine(pen, 40, 23, 24, 41)
        graphics.DrawLine(pen, 24, 41, 40, 41)
        pen.Dispose()
        graphics.Dispose()
        return image

    def move(x, y, area):
        icon.Location = Point(max(area.Left, min(x, area.Right - icon.Width)),
                              max(area.Top, min(y, area.Bottom - icon.Height)))

    def down(sender, event):
        nonlocal anchor, moved
        if event.Button == Forms.MouseButtons.Left:
            anchor = (icon.PointToScreen(event.Location), icon.Location)
            moved = False
            icon.Capture = True

    def drag(sender, event):
        nonlocal moved, position
        if not anchor or not icon.Capture:
            return
        mouse = icon.PointToScreen(event.Location)
        origin, corner = anchor
        dx, dy = mouse.X - origin.X, mouse.Y - origin.Y
        if moved or max(abs(dx), abs(dy)) >= 4:
            moved = True
            move(corner.X + dx, corner.Y + dy, Forms.Screen.FromPoint(mouse).WorkingArea)
            position = icon.Location

    def up(sender, event):
        nonlocal anchor
        if anchor and event.Button == Forms.MouseButtons.Left:
            anchor = None
            icon.Capture = False
            if not moved:
                main.WindowState = previous if previous != minimized else normal
                main.Activate()

    timer = Forms.Timer()
    timer.Interval = 180

    def animate(sender, event):
        from .ears import _speech_state, _manual_mic, _stream_state
        import time

        busy = (_speech_state["phase"] != "idle" or _manual_mic.locked()
                or time.time() < _stream_state.get("awake_until", 0))
        hover = icon.ClientRectangle.Contains(icon.PointToClient(Forms.Cursor.Position))
        icon.BackgroundImage = images[int(hover or (busy and int(time.monotonic() * 4) % 2 == 0))]

    timer.Tick += animate

    def resize(sender, event):
        nonlocal previous, anchor
        if main.WindowState != minimized:
            previous = main.WindowState
            anchor = None
            timer.Stop()
            icon.Hide()
            return
        if icon.Visible:
            return
        area = Forms.Screen.FromControl(main).WorkingArea
        size = round(76 * getattr(main, "DeviceDpi", 96) / 96)
        if not images or images[0].Width != size:
            icon.MinimumSize = Size(size, size)
            icon.MaximumSize = Size(size, size)
            icon.ClientSize = Size(size, size)
            outline = GraphicsPath()
            outline.AddEllipse(0, 0, size, size)
            icon.Region = Region(outline)
            outline.Dispose()
            icon.BackgroundImage = None
            for image in images:
                image.Dispose()
            images[:] = [render(size, False), render(size, True)]
        icon.BackgroundImage = images[0]
        if position is None:
            move(area.Right-size-18, area.Bottom-size-18, area)
        else:
            move(position.X, position.Y, Forms.Screen.FromPoint(position).WorkingArea)
        # Keep focus on the user's next application when minimizing.
        user = ctypes.windll.user32
        handle = ctypes.c_void_p(icon.Handle.ToInt64())
        user.SetWindowLongW(handle, -20, user.GetWindowLongW(handle, -20) | 0x08000000)
        icon.Show()
        timer.Start()

    def close(sender, event):
        timer.Dispose()
        tooltip.Dispose()
        icon.Dispose()
        for image in images:
            image.Dispose()

    icon.MouseDown += down
    icon.MouseMove += drag
    icon.MouseUp += up
    icon.MouseEnter += lambda *_: setattr(icon, "BackgroundImage", images[1])
    icon.MouseLeave += lambda *_: setattr(icon, "BackgroundImage", images[0])
    main.Resize += resize
    main.FormClosed += close
    return icon
