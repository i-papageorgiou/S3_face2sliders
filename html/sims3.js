// Slider data and helpers for CAS Studio.
// EA slider names, panels and FACE keys come from the base game's files; each id is the slider
// name the fit reports. Values come from the server's slider fit. The Mod rows are examples.

const F2S = (() => {
  // CAS panels in the order they appear in the facial editor.
  const PANELS = [
    { id: "head", label: "Head & Face", short: "Head" },
    { id: "jaw", label: "Jaw, Chin & Cheeks", short: "Jaw" },
    { id: "brow", label: "Brow", short: "Brow" },
    { id: "eyes", label: "Eyes", short: "Eyes" },
    { id: "nose", label: "Nose", short: "Nose" },
    { id: "mouth", label: "Mouth", short: "Mouth" },
    { id: "ears", label: "Ears", short: "Ears" },
  ];

  // up/down: the FACE parts for positive and negative values. A slider with no `down` is
  // one-way (bidir: false): it only goes up from 0. Instances are strings: they don't fit a JS
  // number.
  // only: the one gender that has this slider.
  // hiddenInGame: a FACE part used in presets that no in-game slider controls.
  const SLIDERS = [
    { id: "FaceHeight", name: "Face Height", panel: "head", source: "EA", bidir: true, up: { name: "HeadFaceUp", instance: "12117762187853954235" }, down: { name: "HeadFaceDown", instance: "5025793376108675224" } },
    { id: "FaceProfileOut", name: "Face Profile", panel: "head", source: "EA", bidir: false, up: { name: "HeadProfileOut", instance: "8680159045172025830" } },
    { id: "HeadWidth", name: "Head Width", panel: "head", source: "EA", bidir: true, up: { name: "HeadWide", instance: "8347260438457566606" }, down: { name: "HeadThin", instance: "7783160395803130534" } },
    { id: "CheekBoneHeight", name: "Cheek Bone Height", panel: "jaw", source: "EA", bidir: true, up: { name: "JawCheeksBoneUp", instance: "16450900691439044785" }, down: { name: "JawCheeksBoneDown", instance: "13473410614246660274" } },
    { id: "CheekBoneShape", name: "Cheek Bone Shape", panel: "jaw", source: "EA", bidir: true, up: { name: "JawCheekDefined", instance: "4745340835713388284" }, down: { name: "JawCheekSharpness", instance: "8404758196584163442" } },
    { id: "CheekFullness", name: "Cheek Fullness", panel: "jaw", source: "EA", bidir: true, up: { name: "JawCheeksOut", instance: "16954265634971480108" }, down: { name: "JawCheeksIn", instance: "17267327151518722149" } },
    { id: "JawCheekJowls", name: "Cheek Jowls", panel: "jaw", source: "EA", bidir: false, up: { name: "JawCheekJowls", instance: "17349755452668529876" } },
    { id: "ChinDepth", name: "Chin Depth", panel: "jaw", source: "EA", bidir: false, up: { name: "JawChinDepth", instance: "13462888333648851748" } },
    { id: "ChinHeight", name: "Chin Height", panel: "jaw", source: "EA", bidir: true, up: { name: "JawChinUp", instance: "17931508233989772018" }, down: { name: "JawChinDown", instance: "16063315789771845381" } },
    { id: "ChinScale", name: "Chin Scale", panel: "jaw", source: "EA", bidir: true, up: { name: "JawChinScaleUp", instance: "6695855676690084954" }, down: { name: "JawChinScaleDown", instance: "18160885808769836269" } },
    { id: "JawChinUnderLipDepth", name: "Chin Underlip Depth", panel: "jaw", source: "EA", bidir: true, up: { name: "JawChinUnderLipDepthIn", instance: "1109842644582265106" }, down: { name: "JawChinUnderLipDepthOut", instance: "1430907946880602701" } },
    { id: "JawDepth", name: "Jaw Depth", panel: "jaw", source: "EA", bidir: true, up: { name: "JawIn", instance: "15815221858394176836" }, down: { name: "JawOut", instance: "9643837481533384163" } },
    { id: "JawHeight", name: "Jaw Height", panel: "jaw", source: "EA", bidir: true, up: { name: "JawUp", instance: "15815226256440689542" }, down: { name: "JawDown", instance: "11833538954813865153" } },
    { id: "JawShape", name: "Jaw Shape", panel: "jaw", source: "EA", bidir: true, up: { name: "JawChinRound", instance: "8409733362731633363" }, down: { name: "JawChinSquare", instance: "14010647157929933636" } },
    { id: "JawWidth", name: "Jaw Width", panel: "jaw", source: "EA", bidir: true, up: { name: "JawWide", instance: "1696279242339490984" }, down: { name: "JawThin", instance: "3491084640357218240" } },
    { id: "CheekNasoLabial", name: "Nasolabial Crease", panel: "jaw", source: "EA", bidir: false, up: { name: "JawCheekNaso", instance: "16470571780574972188" } },
    { id: "BrowCurve", name: "Brow Curve", panel: "brow", source: "EA", bidir: false, up: { name: "EyesBrowCurve", instance: "11473366672093327802" } },
    { id: "BrowHeight", name: "Brow Height", panel: "brow", source: "EA", bidir: true, up: { name: "EyesBrowsUp", instance: "14833986347389166163" }, down: { name: "EyesBrowsDown", instance: "5375305293244082864" } },
    { id: "BrowRotate", name: "Brow Rotation", panel: "brow", source: "EA", bidir: false, up: { name: "EyesBrowRotate", instance: "6692103919370037092" } },
    { id: "EyeLashThickness", name: "Eyelash Thickness", panel: "brow", source: "EA", bidir: true, up: { name: "EyesLashesThick", instance: "12819711043097329130" }, down: { name: "EyesLashesThin", instance: "1019246632566841846" }, only: "female" },
    { id: "EyesApex", name: "Eye Apex", panel: "eyes", source: "EA", bidir: true, up: { name: "EyesApexInner", instance: "1346854261177365605" }, down: { name: "EyesApexOuter", instance: "205392909703146500" } },
    { id: "EyeCornerHeight", name: "Eye Corner Height", panel: "eyes", source: "EA", bidir: true, up: { name: "EyesCornersUp", instance: "8464220396327174440" }, down: { name: "EyesCornersDown", instance: "7524510744099418271" } },
    { id: "EyeDepth", name: "Eye Depth", panel: "eyes", source: "EA", bidir: true, up: { name: "EyesOut", instance: "18018079694713858113" }, down: { name: "EyesIn", instance: "9861925792452911038" } },
    { id: "EyeDistance", name: "Eye Distance", panel: "eyes", source: "EA", bidir: true, up: { name: "EyesApart", instance: "16187763372444597071" }, down: { name: "EyesClose", instance: "6374823379747522925" } },
    { id: "EyeHeight", name: "Eye Height", panel: "eyes", source: "EA", bidir: true, up: { name: "TranslateEyesUp", instance: "4060827801073228932" }, down: { name: "TranslateEyesDown", instance: "8653038989050034147" } },
    { id: "EyeInnerCornerHeight", name: "Eye Inner Corner Height", panel: "eyes", source: "EA", bidir: true, up: { name: "EyesInnerCornersUp", instance: "548045338285462682" }, down: { name: "EyesInnerCornersDown", instance: "6895051121579570477" } },
    { id: "EyeScale", name: "Eye Scale", panel: "eyes", source: "EA", bidir: true, up: { name: "EyesScaleUp", instance: "5744567296974969272" }, down: { name: "EyesScaleDown", instance: "4002502851697508815" } },
    { id: "EyeShape", name: "Eye Shape", panel: "eyes", source: "EA", bidir: true, up: { name: "EyesRound", instance: "15070433698279955277" }, down: { name: "EyesAsian", instance: "18004833880929244917" } },
    { id: "EyesSocketHeight", name: "Eye Socket Height", panel: "eyes", source: "EA", bidir: true, up: { name: "EyesSocketHigh", instance: "5405242855369095324" }, down: { name: "EyesSocketLow", instance: "15886374075745937566" } },
    { id: "EyeLidHeight", name: "Eyelid Height", panel: "eyes", source: "EA", bidir: true, up: { name: "EyesLidsUp", instance: "530440502431736562" }, down: { name: "EyesLidsDown", instance: "856413149128376069" } },
    { id: "EyesApexLower", name: "Eyes Apex Lower", panel: "eyes", source: "EA", bidir: true, up: { name: "EyesApexLowerInner", instance: "10423113654436308070" }, down: { name: "EyesApexLowerOuter", instance: "2433522359725965979" } },
    { id: "EyesLowerLid", name: "Eyes Lower Lid Height", panel: "eyes", source: "EA", bidir: false, up: { name: "EyesLowerLid", instance: "15868516467444581009" } },
    { id: "EyesUpperLidFlat", name: "Eyes Upper Lid Height", panel: "eyes", source: "EA", bidir: false, up: { name: "EyesUpperLidFlat", instance: "18157910235868004621" } },
    { id: "EyeRotation", name: "Rotate Eyes", panel: "eyes", source: "EA", bidir: false, up: { name: "EyesRotate", instance: "7472394131840335130" } },
    { id: "EyesDown", name: "Eyes Down", panel: "eyes", source: "EA", bidir: false, up: { name: "EyesDown", instance: "3977651574606642931" }, hiddenInGame: true },
    { id: "BridgeDepth", name: "Bridge Depth", panel: "nose", source: "EA", bidir: true, up: { name: "NoseBridgeIn", instance: "13999726544189898714" }, down: { name: "NoseBridgeOut", instance: "3300161524562188341" } },
    { id: "NoseBridgeHeight", name: "Bridge Height", panel: "nose", source: "EA", bidir: false, up: { name: "NoseBridgeHeight", instance: "16121406399348116870" } },
    { id: "NoseBridgeRotate", name: "Bridge Rotate", panel: "nose", source: "EA", bidir: false, up: { name: "NoseBridgeRotate", instance: "10016625304792660798" } },
    { id: "BridgeWidth", name: "Bridge Width", panel: "nose", source: "EA", bidir: true, up: { name: "NoseBridgeScaleUp", instance: "13179918774570163372" }, down: { name: "NoseBridgeScaleDown", instance: "15909487177586845419" } },
    { id: "NoseDefinition", name: "Nose Definition", panel: "nose", source: "EA", bidir: true, up: { name: "NoseThinSharp", instance: "3044192799933264907" }, down: { name: "NoseBroadBlunt", instance: "8500902807602424253" } },
    { id: "NoseHeight", name: "Nose Height", panel: "nose", source: "EA", bidir: true, up: { name: "NoseUp", instance: "13763086874469529679" }, down: { name: "NoseDown", instance: "15550726457523747572" } },
    { id: "NoseLength", name: "Nose Length", panel: "nose", source: "EA", bidir: true, up: { name: "NoseOut", instance: "2798373290399782076" }, down: { name: "NoseIn", instance: "13763108864702093909" } },
    { id: "NoseMass", name: "Nose Mass", panel: "nose", source: "EA", bidir: false, up: { name: "NoseMass", instance: "2790160643681908832" } },
    { id: "NoseRotate", name: "Nose Rotate", panel: "nose", source: "EA", bidir: true, up: { name: "NoseRotateX", instance: "5619078313707428151" }, down: { name: "NoseRotateNegX", instance: "11226734291800049767" } },
    { id: "NoseScale", name: "Nose Scale", panel: "nose", source: "EA", bidir: true, up: { name: "NoseScaleUp", instance: "18224125503436700341" }, down: { name: "NoseScaleDown", instance: "12795808240780548206" } },
    { id: "NoseTipDepth", name: "Nose Tip Depth", panel: "nose", source: "EA", bidir: true, up: { name: "NoseTipDepthIn", instance: "2862127160294218559" }, down: { name: "NoseTipDepthOut", instance: "15264000209361617874" } },
    { id: "NoseTipRotate", name: "Nose Tip Rotate", panel: "nose", source: "EA", bidir: false, up: { name: "NoseTipRotate", instance: "3124390389641327814" } },
    { id: "NoseTipScale", name: "Nose Tip Scale", panel: "nose", source: "EA", bidir: true, up: { name: "NoseTipScaleUp", instance: "5172532693825507076" }, down: { name: "NoseTipScaleDown", instance: "5179341510869405283" } },
    { id: "NoseWidth", name: "Nose Width", panel: "nose", source: "EA", bidir: true, up: { name: "NoseWide", instance: "7451785378909808421" }, down: { name: "NoseThin", instance: "5626017733447714577" } },
    { id: "NoseNostrilDefinition", name: "Nostril Definition", panel: "nose", source: "EA", bidir: false, up: { name: "NoseNostrilDefinition", instance: "4308429715706506938" } },
    { id: "NostrilHeight", name: "Nostril Height", panel: "nose", source: "EA", bidir: true, up: { name: "NoseNostrilsUp", instance: "12320700758629429599" }, down: { name: "NoseNostrilsDown", instance: "16439125418466970788" } },
    { id: "NoseNostrilScale", name: "Nostril Scale", panel: "nose", source: "EA", bidir: false, up: { name: "NoseNostrilScale", instance: "15945062067492505513" } },
    { id: "NoseBroadSharp", name: "Nose Broad Sharp", panel: "nose", source: "EA", bidir: false, up: { name: "NoseBroadSharp", instance: "2246305138388174448" }, hiddenInGame: true },
    { id: "NoseThinBlunt", name: "Nose Thin Blunt", panel: "nose", source: "EA", bidir: false, up: { name: "NoseThinBlunt", instance: "16918520475716400486" }, hiddenInGame: true },
    { id: "LowerLipShape", name: "Lower Lip Shape", panel: "mouth", source: "EA", bidir: false, up: { name: "MouthLipLowerShape", instance: "7415512539679019363" } },
    { id: "LowerLipThickness", name: "Lower Lip Thickness", panel: "mouth", source: "EA", bidir: true, up: { name: "MouthLowerLipFull", instance: "14514588161971030411" }, down: { name: "MouthLowerLipThin", instance: "4877756873285510597" } },
    { id: "LowerLipWidth", name: "Lower Lip Width", panel: "mouth", source: "EA", bidir: true, up: { name: "MouthLowerLipBroad", instance: "7905761216087252104" }, down: { name: "MouthLowerLipNarrow", instance: "17667125657262145289" } },
    { id: "MouthCornerDepth", name: "Mouth Corner Depth", panel: "mouth", source: "EA", bidir: true, up: { name: "MouthDepthIn", instance: "10122933083814288028" }, down: { name: "MouthDepthOut", instance: "9459683107780600827" } },
    { id: "MouthCornersRotate", name: "Mouth Corners Rotate", panel: "mouth", source: "EA", bidir: false, up: { name: "MouthCornersRotate", instance: "2036218876017544017" } },
    { id: "MouthCurve", name: "Mouth Curve", panel: "mouth", source: "EA", bidir: true, up: { name: "MouthCurveDown", instance: "3159271967359523283" }, down: { name: "MouthCurveUp", instance: "13106090920401157460" } },
    { id: "MouthDefinition", name: "Mouth Definition", panel: "mouth", source: "EA", bidir: true, up: { name: "MouthLipUpperDefinition", instance: "1568220582654637636" }, down: { name: "MouthRound", instance: "5066785345631943450" } },
    { id: "MouthDepth", name: "Mouth Depth", panel: "mouth", source: "EA", bidir: true, up: { name: "MouthIn", instance: "10330602392704819395" }, down: { name: "MouthOut", instance: "10716137077191670206" } },
    { id: "MouthHeight", name: "Mouth Height", panel: "mouth", source: "EA", bidir: true, up: { name: "TranslateMouthUp", instance: "8031674603501287321" }, down: { name: "TranslateMouthDown", instance: "9441757136454826234" } },
    { id: "MouthWidth", name: "Mouth Width", panel: "mouth", source: "EA", bidir: true, up: { name: "MouthWide", instance: "5521802810924284827" }, down: { name: "MouthThin", instance: "6024550104736657559" } },
    { id: "UpperLipShape", name: "Upper Lip Shape", panel: "mouth", source: "EA", bidir: false, up: { name: "MouthLipUpperShape", instance: "1617798899500244382" } },
    { id: "UpperLipThickness", name: "Upper Lip Thickness", panel: "mouth", source: "EA", bidir: true, up: { name: "MouthUpperLipFull", instance: "17464272482322430634" }, down: { name: "MouthUpperLipThin", instance: "8600597976735990420" } },
    { id: "UpperLipWidth", name: "Upper Lip Width", panel: "mouth", source: "EA", bidir: true, up: { name: "MouthUpperLipBroad", instance: "10362996390297141307" }, down: { name: "MouthUpperLipNarrow", instance: "15390576813227971788" } },
    { id: "MouthDown", name: "Mouth Down", panel: "mouth", source: "EA", bidir: false, up: { name: "MouthDown", instance: "16190205806971164394" }, hiddenInGame: true },
    { id: "MouthLipsFull", name: "Mouth Lips Full", panel: "mouth", source: "EA", bidir: false, up: { name: "MouthLipsFull", instance: "13825098167718539363" }, hiddenInGame: true },
    { id: "MouthLipsThin", name: "Mouth Lips Thin", panel: "mouth", source: "EA", bidir: false, up: { name: "MouthLipsThin", instance: "2615947656484255789" }, hiddenInGame: true },
    { id: "MouthUp", name: "Mouth Up", panel: "mouth", source: "EA", bidir: false, up: { name: "MouthUp", instance: "10330571606379229545" }, hiddenInGame: true },
    { id: "EarsRotateY", name: "Ears Rotate", panel: "ears", source: "EA", bidir: false, up: { name: "EarsRotateY", instance: "9724731776989110064" } },
    { id: "EarsBig", name: "Ears Scale", panel: "ears", source: "EA", bidir: false, up: { name: "EarsBig", instance: "6823239853802565732" } },
    { id: "jaw_angle", name: "Jaw Angle Definition", panel: "jaw", source: "Mod", pack: "Example Jaw Sliders", bidir: false },
    { id: "upper_lid", name: "Upper Lid Hood", panel: "eyes", source: "Mod", pack: "Example Eyelid Sliders", bidir: false },
    { id: "alar_flare", name: "Alar Flare", panel: "nose", source: "Mod", pack: "Example Nose Detail Pack", bidir: true },
    { id: "philtrum", name: "Philtrum Depth", panel: "mouth", source: "Mod", pack: "Example Lip Sliders", bidir: false },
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
    if (s.hiddenInGame) {
      return `<span class="badge warn" title="No in-game slider controls this, but it is saved in the preset.">Hidden in game</span>`;
    }
    return s.source === "EA"
      ? `<span class="badge ea">EA</span>`
      : `<span class="badge mod" title="${s.pack}">Mod</span>`;
  }


  return { PANELS, SLIDERS, LOADING_LINES, plumbob, panelLabel, sourceBadge };
})();
