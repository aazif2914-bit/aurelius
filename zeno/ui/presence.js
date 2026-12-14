(() => {
  const canvas = document.getElementById('presence-core');
  const context = canvas.getContext('2d');
  if (!context) return;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const tau = Math.PI * 2;
  const golden = Math.PI * (3 - Math.sqrt(5));
  const dots = Array.from({length: 1040}, (_, index) => {
    const height = 1 - 2 * (index + .5) / 1040;
    return [height, Math.sqrt(1 - height * height), golden * index];
  });
  const colors = {
    offline: '144,141,125',
    online: '255,187,107',
    listening: '195,237,156',
    thinking: '255,150,113',
    speaking: '255,216,142'
  };
  let previous = -100;
  let previousState = '';
  let energy = 0;

  function draw(now) {
    requestAnimationFrame(draw);
    if (document.hidden || activeView !== 'home' || now - previous < 32) return;
    previous = now;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    const ratio = Math.min(devicePixelRatio || 1, 2);
    const state = document.body.dataset.state || 'offline';
    const sizedWidth = Math.round(width * ratio);
    const sizedHeight = Math.round(height * ratio);
    const resized = sizedWidth !== canvas.width || sizedHeight !== canvas.height;
    if (!width || !height || (motion.matches && !resized && state === previousState)) return;
    if (resized) {
      canvas.width = sizedWidth;
      canvas.height = sizedHeight;
    }
    previousState = state;

    const t = motion.matches ? 0 : now / 1000;
    const tint = alpha => 'rgba(' + (colors[state] || colors.online) + ',' + alpha + ')';
    const mic = state === 'listening' ? Math.min(1, (presenceStream.level || 0) * 9) : 0;
    const targetEnergy = state === 'speaking' ? .76 : state === 'thinking' ? .43 :
                         state === 'offline' ? .04 : .12 + mic;
    energy += (targetEnergy - energy) * .12;
    const radius = Math.min(height * .27, width * .244);
    const rotation = t * (state === 'thinking' ? .65 : .3);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);
    context.save();
    context.translate(width * .5, height * .51);

    const haze = context.createRadialGradient(0, 0, 0, 0, 0, radius * 2.16);
    haze.addColorStop(0, tint(.22 + .14 * energy));
    haze.addColorStop(.26, tint(.21));
    haze.addColorStop(.56, tint(.09));
    haze.addColorStop(1, tint(0));
    context.fillStyle = haze;
    context.fillRect(-radius * 2.16, -radius * 2.16, radius * 4.32, radius * 4.32);

    context.lineWidth = 1;
    for (const [scale, alpha] of [[1.29, .26], [1.47, .52], [1.69, .21]]) {
      context.beginPath();
      context.arc(0, 0, radius * scale, 0, tau);
      context.strokeStyle = tint(alpha);
      context.stroke();
    }
    for (let tick = 0; tick < 84; tick++) {
      const angle = tau * tick / 84;
      const inner = radius * (tick % 7 === 0 ? 1.48 : 1.58);
      const outer = radius * 1.65;
      context.strokeStyle = tint(tick % 7 === 0 ? .67 : .28);
      context.beginPath();
      context.moveTo(Math.cos(angle) * inner, Math.sin(angle) * inner);
      context.lineTo(Math.cos(angle) * outer, Math.sin(angle) * outer);
      context.stroke();
    }
    for (const [offset, length] of [[.2, .31], [2.6, .78], [4.05, .4]]) {
      context.beginPath();
      context.arc(0, 0, radius * 1.76, offset - rotation * .38, offset + length - rotation * .38);
      context.strokeStyle = tint(.55 + energy * .29);
      context.lineWidth = 2;
      context.stroke();
    }

    context.globalCompositeOperation = 'lighter';
    const pitch = .32 + Math.sin(t * .48) * .08;
    const cosPitch = Math.cos(pitch), sinPitch = Math.sin(pitch);
    for (const [y, belt, azimuth] of dots) {
      const angle = azimuth + rotation;
      const depth = Math.sin(angle) * belt;
      const wave = Math.sin(angle * 3.1 - y * 8 + t * 1.5) * (.055 + .043 * energy);
      const scale = radius * (1 + wave);
      const x = Math.cos(angle) * belt * scale;
      const rotatedY = (y * cosPitch - depth * sinPitch) * scale;
      const facing = depth * cosPitch + y * sinPitch;
      const alpha = Math.max(.08, .31 + .27 * facing + wave);
      const size = (.8 + .46 * (facing + 1)) * Math.max(.9, radius / 82);
      context.fillStyle = tint(alpha);
      context.fillRect(x, rotatedY, size, size);
    }

    for (const [angle, size, alpha] of [[-.4, 1.45, .42], [.44, 1.53, .38]]) {
      context.beginPath();
      context.ellipse(0, 0, radius * size, radius * .39, angle, 0, tau);
      context.strokeStyle = tint(alpha);
      context.lineWidth = 1;
      context.stroke();
      const longitude = rotation * 1.8 + angle * 2;
      const x = Math.cos(longitude) * radius * size;
      const y = Math.sin(longitude) * radius * .39;
      const orbitX = x * Math.cos(angle) - y * Math.sin(angle);
      const orbitY = x * Math.sin(angle) + y * Math.cos(angle);
      context.beginPath();
      context.arc(orbitX, orbitY, 2.4 + energy, 0, tau);
      context.fillStyle = tint(.95);
      context.shadowColor = tint(.85);
      context.shadowBlur = 12;
      context.fill();
      context.shadowBlur = 0;
    }
    context.restore();
  }

  requestAnimationFrame(draw);
})();
