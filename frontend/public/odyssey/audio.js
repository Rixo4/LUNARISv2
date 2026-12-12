/* Original procedural score and engine cues. No external audio samples. */
function createMissionAudio() {
  const context = new AudioContext();
  const master = context.createGain();
  const capture = context.createMediaStreamDestination();
  master.gain.value = 0;
  master.connect(context.destination);
  master.connect(capture);

  const noise = context.createBuffer(1, context.sampleRate * 3, context.sampleRate);
  const data = noise.getChannelData(0);
  let seed = 4261;
  let rolling = 0;
  for (let i = 0; i < data.length; i++) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    rolling = .91 * rolling + .09 * (seed / 2147483648 - 1);
    data[i] = rolling * 2.4;
  }
  const engine = context.createBufferSource();
  engine.buffer = noise;
  engine.loop = true;
  const filter = context.createBiquadFilter();
  filter.type = 'lowpass';
  const thrust = context.createGain();
  thrust.gain.value = 0;
  engine.connect(filter).connect(thrust).connect(master);
  engine.start();

  const score = context.createGain();
  score.gain.value = 0;
  score.connect(master);
  for (const [frequency, level] of [[55,.57],[82.41,.22],[110.13,.12],[164.81,.06]]) {
    const voice = context.createOscillator();
    const gain = context.createGain();
    voice.type = 'sine';
    voice.frequency.value = frequency;
    gain.gain.value = level;
    voice.connect(gain).connect(score);
    voice.start();
  }

  function update(time, playing, muted, camera) {
    const now = context.currentTime;
    master.gain.setTargetAtTime(playing && !muted ? .43 : 0, now, .09);
    const launch = time > 1.2 && time < 28;
    const descent = time > 69 && time < 95.9;
    const throttle = launch ? .48 * smooth((time - 1.2) / 2) * (1 - smooth((time - 23) / 5)) :
      descent && camera === 'Spacecraft' ? .15 * smooth((time - 69) / 2) * (1 - smooth((time - 94) / 1.9)) : 0;
    thrust.gain.setTargetAtTime(throttle, now, .075);
    filter.frequency.setTargetAtTime(launch ? 225 : 100, now, .1);
    score.gain.setTargetAtTime(.055 + .025 * Math.sin(time * .095) + .035 * smooth((time - 93) / 4), now, .18);
  }
  return { context, capture, update };
}
