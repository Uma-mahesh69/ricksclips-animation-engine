import { WORDS } from "./timing.js";
import { KROC, SONNEBORN, OPERATOR, CREW, CUSTOMER } from "./mcdonalds_cast.js";

const FPS = 30;
const DEFAULT_SECONDS = 49;
const SET_X = { diner: 0, office: 55, lot: 110, board: 165 };
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = (t) => t * t * (3 - 2 * t);
const normalized = (s) => String(s).toLowerCase().replace(/[^a-z0-9]/g, "");

function frameFor(token, occurrence, fallbackSeconds) {
  const found = WORDS.filter((word) => normalized(word.w) === normalized(token))[occurrence];
  return found ? Math.round(found.s * FPS) : Math.round(fallbackSeconds * FPS);
}

export const TOTAL = WORDS.length
  ? Math.ceil((Math.max(...WORDS.map((word) => word.e)) + 0.35) * FPS)
  : DEFAULT_SECONDS * FPS;
export const XF = 8;

const starts = [
  0,
  frameFor("site", 0, 6.3),
  frameFor("First", 0, 12.5),
  frameFor("Wait", 0, 19.0),
  frameFor("address", 0, 25.3),
  frameFor("Monopoly", 0, 31.5),
  frameFor("twist", 0, 37.2),
  frameFor("before", 0, 44.0),
].map((frame) => clamp(frame, 0, TOTAL - 1));

const definitions = [
  ["hook", "lot"],
  ["site", "office"],
  ["first", "lot"],
  ["wait", "office"],
  ["address", "diner"],
  ["Monopoly", "board"],
  ["twist", "lot"],
  ["final", "lot"],
];

export const SHOTS = definitions.map(([id, set], index) => ({
  id,
  set,
  a: starts[index],
  b: Math.max(starts[index], (starts[index + 1] ?? TOTAL) - 1),
}));

export function shotAt(frame) {
  return SHOTS.find((shot) => frame >= shot.a && frame <= shot.b) ?? SHOTS[SHOTS.length - 1];
}

const CAMERA = {
  diner: {
    pos: [[-2.2, 4.1, 10.2], [2.4, 4.3, 8.5], [0.2, 5.0, 9.0]],
    look: [[0, 1.4, 0], [1.0, 1.6, 0], [-0.5, 1.5, 0]],
    fov: 40,
  },
  office: {
    pos: [[-1.6, 4.5, 9.4], [2.2, 4.2, 8.2], [0, 5.1, 8.8]],
    look: [[0, 1.5, 0], [0.8, 1.4, 0], [-0.4, 1.5, 0]],
    fov: 39,
  },
  lot: {
    pos: [[-2.5, 4.8, 11], [2.5, 4.1, 9.5], [0.4, 5.4, 10]],
    look: [[0, 1.4, 0], [0.8, 1.5, 0], [-0.8, 1.6, 0]],
    fov: 41,
  },
  board: {
    pos: [[-2.2, 5.2, 9.2], [2.2, 4.4, 8.5], [0, 5.6, 9]],
    look: [[0, 1.1, 0], [0.8, 1.2, 0], [-0.3, 1.1, 0]],
    fov: 40,
  },
};

function atPath(path, t) {
  const scaled = clamp(t) * (path.length - 1);
  const index = Math.min(path.length - 2, Math.floor(scaled));
  const local = smooth(scaled - index);
  return path[index].map((value, axis) => lerp(value, path[index + 1][axis], local));
}

export function camAt(frame, shotId) {
  const shot = SHOTS.find((item) => item.id === shotId) ?? shotAt(frame);
  const path = CAMERA[shot.set];
  const duration = Math.max(1, shot.b - shot.a);
  const t = clamp((frame - shot.a) / duration);
  const pos = atPath(path.pos, t);
  const look = atPath(path.look, t);
  const orbit = Math.sin((frame / FPS) * 1.25) * 0.09;
  const beat = currentBeat(frame, shot.id);
  const pulse = beat ? Math.sin(Math.PI * clamp((frame - beat.frame) / 54)) : 0;
  if (beat?.camera === "push" || beat?.camera === "whip-in") pos[2] -= pulse * (beat.camera === "push" ? 0.32 : 0.62);
  if (beat?.camera === "pull-back") pos[2] += pulse * 0.42;
  if (beat?.camera === "pan-right" || beat?.camera === "whip-right") pos[0] += pulse * (beat.camera === "pan-right" ? 0.3 : 0.52);
  if (beat?.camera === "pan-left") pos[0] -= pulse * 0.3;
  if (beat?.camera === "orbit") pos[0] += pulse * 0.36;
  if (beat?.camera === "tilt-down") look[1] -= pulse * 0.28;
  if (beat?.camera === "rack-focus") look[1] += pulse * 0.12;
  const groupShot = STAGES[shot.id].length >= 3;
  if (groupShot) {
    pos[2] += 2.1;
  }
  const x = SET_X[shot.set];
  return {
    pos: [pos[0] + x + orbit, pos[1] + Math.sin(t * Math.PI) * 0.12, pos[2]],
    look: [look[0] + x, look[1], look[2]],
    fov: path.fov + (groupShot ? 4 : 0) + Math.sin((frame / FPS) * 0.7) * 1.2,
    roll: Math.sin((frame / FPS) * 0.9) * 0.35 + (beat?.camera === "whip-in" ? pulse * 0.55 : 0),
  };
}

export function dofAt(frame, shotId) {
  const camera = camAt(frame, shotId);
  return { focus: Math.max(5, Math.hypot(camera.pos[0] - camera.look[0], camera.pos[1] - camera.look[1], camera.pos[2] - camera.look[2])), cinf: 0 };
}

const SPEAKERS = {
  hook: "kroc",
  site: "sonneborn",
  first: "sonneborn",
  wait: "kroc",
  address: "operator",
  Monopoly: "sonneborn",
  twist: "kroc",
  final: "operator",
};
const CAST = { kroc: KROC, sonneborn: SONNEBORN, operator: OPERATOR, crew: CREW, customer: CUSTOMER };

const STAGES = {
  hook: [["kroc", -1.5, 1.8, "point"], ["sonneborn", 1.3, 2.0, "chin"]],
  site: [["sonneborn", 0.9, 2.2, "point"], ["kroc", -1.5, 2.0, "think"], ["customer", 2.2, 2.8, "cross"]],
  first: [["sonneborn", 0.7, 2.2, "point"], ["operator", -1.1, 2.1, "think"], ["customer", 2.2, 2.8, "wave"]],
  wait: [["kroc", -1.5, 2.1, "chin"], ["sonneborn", 1.2, 2.0, "holdUp"]],
  address: [["operator", -1.1, 2.0, "holdUp"], ["crew", 0.7, 2.3, "staff"], ["customer", 2.2, 2.8, "think"]],
  Monopoly: [["sonneborn", 0.7, 2.1, "point"], ["kroc", -1.1, 2.2, "chin"], ["operator", 2.1, 2.8, "staff"]],
  twist: [["kroc", -1.1, 2.1, "point"], ["operator", 0.7, 2.2, "hold"], ["customer", 2.2, 2.8, "smile"]],
  final: [["operator", -1.1, 2.0, "wave"], ["crew", 0.7, 2.2, "staff"], ["customer", 2.2, 2.7, "thumb"]],
};

const EXPR = {
  kroc: { hook: "shock", site: "think", first: "smile", wait: "think", address: "grin", Monopoly: "smile", twist: "smirk", final: "grin" },
  sonneborn: { hook: "smirk", site: "think", first: "grin", wait: "think", address: "smile", Monopoly: "smirk", twist: "smile", final: "smile" },
  operator: { hook: "neutral", site: "neutral", first: "think", wait: "neutral", address: "grin", Monopoly: "smile", twist: "smile", final: "beam" },
  crew: { hook: "neutral", site: "neutral", first: "neutral", wait: "neutral", address: "smile", Monopoly: "smile", twist: "neutral", final: "grin" },
  customer: { hook: "neutral", site: "neutral", first: "smile", wait: "think", address: "smile", Monopoly: "smile", twist: "grin", final: "grin" },
};

const ACTION_BEATS = [
  { shot: "hook", word: "plants", occurrence: 0, fallback: 0.3, actor: "kroc", L: "point", expr: "grin", camera: "push", dx: 0.35 },
  { shot: "hook", word: "bill", occurrence: 0, fallback: 1.6, actor: "sonneborn", L: "holdUp", expr: "smirk", camera: "pan-right", dx: -0.24 },
  { shot: "site", word: "site", occurrence: 0, fallback: 6.3, actor: "sonneborn", L: "point", expr: "think", camera: "orbit", dx: 0.26 },
  { shot: "site", word: "register", occurrence: 0, fallback: 8.4, actor: "sonneborn", L: "holdUp", expr: "smile", camera: "rack-focus", dx: 0.12 },
  { shot: "site", word: "lease", occurrence: 0, fallback: 9.5, actor: "kroc", R: "point", expr: "shock", camera: "push", dx: -0.22 },
  { shot: "site", word: "dirt", occurrence: 0, fallback: 11.1, actor: "customer", L: "cross", expr: "think", camera: "whip-right", dx: 0.18 },
  { shot: "first", word: "First", occurrence: 0, fallback: 12.5, actor: "sonneborn", L: "point", expr: "grin", camera: "tilt-down", dx: 0.28 },
  { shot: "first", word: "Then", occurrence: 0, fallback: 14.2, actor: "operator", R: "staff", expr: "smile", camera: "pan-left", dx: -0.2 },
  { shot: "first", word: "Soon", occurrence: 0, fallback: 15.6, actor: "kroc", L: "wave", expr: "smile", camera: "pull-back", dx: 0.1 },
  { shot: "wait", word: "Wait", occurrence: 0, fallback: 19.0, actor: "kroc", L: "up", expr: "shock", camera: "whip-in", dx: -0.32 },
  { shot: "wait", word: "price", occurrence: 0, fallback: 22.0, actor: "kroc", L: "cross", expr: "stern", camera: "orbit", dx: 0.16 },
  { shot: "address", word: "crew", occurrence: 0, fallback: 25.8, actor: "operator", R: "staff", expr: "grin", camera: "pan-right", dx: -0.24 },
  { shot: "Monopoly", word: "Monopoly", occurrence: 0, fallback: 31.5, actor: "sonneborn", L: "point", expr: "smirk", camera: "tilt-down", dx: 0.22 },
  { shot: "twist", word: "twist", occurrence: 0, fallback: 37.2, actor: "kroc", L: "holdUp", expr: "shock", camera: "push", dx: 0.26 },
  { shot: "final", word: "slides", occurrence: 0, fallback: 46.5, actor: "operator", R: "holdUp", expr: "smile", camera: "pull-back", dx: -0.16 },
].map((beat) => ({ ...beat, frame: frameFor(beat.word, beat.occurrence, beat.fallback) }));

function currentBeat(frame, shotId, actorName = null) {
  return ACTION_BEATS
    .filter((beat) => beat.shot === shotId && frame >= beat.frame && (!actorName || beat.actor === actorName))
    .at(-1);
}

export function actorsAt(frame, T, shotId) {
  const shot = SHOTS.find((item) => item.id === shotId) ?? shotAt(frame);
  const stage = STAGES[shot.id];
  const u = clamp((frame - shot.a) / Math.max(1, shot.b - shot.a));
  const speaker = SPEAKERS[shot.id];
  return stage.map(([name, x, z, gesture], index) => {
    const active = name === speaker;
    const talking = active && Math.floor(frame / 4) % 2 === 0;
    const beat = currentBeat(frame, shot.id, name);
    const pose = {
      expr: beat?.expr ?? EXPR[name][shot.id],
      talk: talking ? 0.8 : 0,
      L: beat?.L ?? (index % 2 ? "hold" : gesture),
      R: beat?.R ?? (index % 2 ? gesture : "hang"),
      headTilt: index % 2 ? -3 : 2,
    };
    const key = JSON.stringify([name, pose.expr, pose.talk > 0, pose.L, pose.R, pose.headTilt]);
    const move = beat ? smooth(clamp((frame - beat.frame) / 18)) * beat.dx : 0;
    return {
      key,
      x: SET_X[shot.set] + x + move + Math.sin((frame / FPS) * 1.4 + index) * 0.08 + (u - 0.5) * 0.32,
      y: shot.set === "board" ? 0.66 : 0,
      z,
      s: name === "customer" ? 0.94 : 1.08,
      draw({ g }) {
        g.save();
        g.translate(300, 975);
        T.rick(g, CAST[name], pose);
        g.restore();
      },
    };
  });
}
