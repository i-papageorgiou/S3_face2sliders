// Sample data and helpers for the CAS Studio mock-up.
// All slider values here are made up for illustration; nothing is read from game files.

const F2S = (() => {
  // CAS panels in the order they appear in the facial editor.
  const PANELS = [
    { id: "head", label: "Head & Face", short: "Head" },
    { id: "jaw", label: "Jaw & Chin", short: "Jaw" },
    { id: "brow", label: "Brow", short: "Brow" },
    { id: "eyes", label: "Eyes", short: "Eyes" },
    { id: "nose", label: "Nose", short: "Nose" },
    { id: "mouth", label: "Mouth", short: "Mouth" },
    { id: "ears", label: "Ears", short: "Ears" },
  ];

  // value: MasterController display value (weight × 256). impact: share of fitted change, 0..1.
  const SLIDERS = [
    { id: "head_width", name: "Head Width", panel: "head", source: "EA", bidir: true, value: -38, impact: 0.62 },
    { id: "head_height", name: "Head Height", panel: "head", source: "EA", bidir: true, value: 24, impact: 0.31 },
    { id: "cheek_fullness", name: "Cheek Fullness", panel: "head", source: "EA", bidir: true, value: -71, impact: 0.55 },
    { id: "cheekbone_height", name: "Cheekbone Height", panel: "head", source: "EA", bidir: true, value: 52, impact: 0.48 },
    { id: "jaw_width", name: "Jaw Width", panel: "jaw", source: "EA", bidir: true, value: 64, impact: 0.81 },
    { id: "chin_length", name: "Chin Length", panel: "jaw", source: "EA", bidir: true, value: -45, impact: 0.44 },
    { id: "chin_width", name: "Chin Width", panel: "jaw", source: "EA", bidir: true, value: 18, impact: 0.2 },
    { id: "jaw_angle", name: "Jaw Angle Definition", panel: "jaw", source: "Mod", pack: "Example Jaw Sliders", bidir: false, value: 96, impact: 0.37 },
    { id: "brow_depth", name: "Brow Ridge Depth", panel: "brow", source: "EA", bidir: true, value: 30, impact: 0.26 },
    { id: "brow_height", name: "Brow Height", panel: "brow", source: "EA", bidir: true, value: -22, impact: 0.18 },
    { id: "eye_size", name: "Eye Size", panel: "eyes", source: "EA", bidir: true, value: -88, impact: 0.74 },
    { id: "eye_spacing", name: "Eye Spacing", panel: "eyes", source: "EA", bidir: true, value: 27, impact: 0.33 },
    { id: "eye_height", name: "Eye Height", panel: "eyes", source: "EA", bidir: true, value: 12, impact: 0.12 },
    { id: "eye_tilt", name: "Eye Tilt", panel: "eyes", source: "EA", bidir: true, value: -34, impact: 0.29 },
    { id: "upper_lid", name: "Upper Lid Hood", panel: "eyes", source: "Mod", pack: "Example Eyelid Sliders", bidir: false, value: 58, impact: 0.22 },
    { id: "nose_width", name: "Nose Width", panel: "nose", source: "EA", bidir: true, value: 41, impact: 0.52 },
    { id: "nose_length", name: "Nose Length", panel: "nose", source: "EA", bidir: true, value: 66, impact: 0.58 },
    { id: "bridge_height", name: "Bridge Height", panel: "nose", source: "EA", bidir: true, value: 79, impact: 0.46 },
    { id: "nostril_scale", name: "Nostril Scale", panel: "nose", source: "EA", bidir: true, value: -19, impact: 0.15 },
    { id: "alar_flare", name: "Alar Flare", panel: "nose", source: "Mod", pack: "Example Nose Detail Pack", bidir: true, value: 33, impact: 0.19 },
    { id: "mouth_width", name: "Mouth Width", panel: "mouth", source: "EA", bidir: true, value: -26, impact: 0.36 },
    { id: "upper_lip", name: "Upper Lip Thickness", panel: "mouth", source: "EA", bidir: true, value: -54, impact: 0.41 },
    { id: "lower_lip", name: "Lower Lip Thickness", panel: "mouth", source: "EA", bidir: true, value: 21, impact: 0.24 },
    { id: "philtrum", name: "Philtrum Depth", panel: "mouth", source: "Mod", pack: "Example Lip Sliders", bidir: false, value: 40, impact: 0.14 },
    { id: "ear_size", name: "Ear Size", panel: "ears", source: "EA", bidir: true, value: 15, impact: 0.09 },
    { id: "ear_angle", name: "Ear Angle", panel: "ears", source: "EA", bidir: true, value: -10, impact: 0.06 },
  ];

  const LOADING_LINES = [
    "Finding the face…",
    "Placing 478 landmarks…",
    "Estimating nose projection…",
    "Aligning to the Sim head…",
    "Reticulating jawlines…",
    "Solving for slider weights…",
    "Pruning to the strongest sliders…",
    "Building the face presets…",
  ];

  // The Sims 3 plumbob (© EA, see assets/SOURCES.md).
  const plumbobImg = `<img src="assets/plumbob.png" alt="" draggable="false">`;

  function plumbob(extraClass = "") {
    return `<span class="plumbob ${extraClass}">${plumbobImg}</span>`;
  }

  function panelLabel(id) {
    return PANELS.find((p) => p.id === id)?.label ?? id;
  }

  function sourceBadge(s) {
    return s.source === "EA"
      ? `<span class="badge ea">EA</span>`
      : `<span class="badge mod" title="${s.pack}">Mod</span>`;
  }


  return { PANELS, SLIDERS, LOADING_LINES, plumbob, panelLabel, sourceBadge };
})();
