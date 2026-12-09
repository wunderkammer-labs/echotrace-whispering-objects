import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';

const source = 'docs/design_tokens.json';
const destination = 'hub/dashboard/static/css/design-tokens.css';
const { meta, textStyles } = JSON.parse(readFileSync(source, 'utf8'));
const collections = Object.values(meta.variableCollections);
const variables = meta.variables;
const visitorCollection = 'Visitor pages / Art direction';
const selectors = [
  ['core', 'Mode 1', ':root'],
  ['semantic', 'Default', '[data-staff-theme="default"]'],
  ['semantic', 'High contrast', '[data-staff-theme="high-contrast"]'],
  [visitorCollection, 'Exhibit', '[data-visitor-design="exhibit"]'],
];

function cssName(name) {
  return name.toLowerCase().replace(/[^a-z0-9_-]+/g, '-');
}

function number(value) {
  if (!Number.isFinite(value)) throw new Error(`Invalid number: ${value}`);
  return value.toString();
}

function variableName(variable) {
  const collection = meta.variableCollections[variable.variableCollectionId];
  const prefix = collection.name === visitorCollection ? 'visitor-' : '';
  return `--${prefix}${cssName(variable.name)}`;
}

function cssValue(variable, mode, depth = 0) {
  if (depth >= Object.keys(variables).length) throw new Error('Cyclic token alias');
  const value = variable.valuesByMode[mode];
  if (value === undefined) throw new Error(`Missing value for ${variable.name} in ${mode}`);
  if (value?.type === 'VARIABLE_ALIAS') {
    const target = variables[value.id];
    if (!target) throw new Error(`Missing token alias target ${value.id}`);
    if (target.resolvedType !== variable.resolvedType) throw new Error('Incompatible token alias');
    const targetCollection = meta.variableCollections[target.variableCollectionId];
    cssValue(target, targetCollection.id === variable.variableCollectionId
      ? mode : targetCollection.defaultModeId, depth + 1);
    return `var(${variableName(target)})`;
  }
  if (variable.resolvedType === 'COLOR') {
    const channels = ['r', 'g', 'b'].map(channel => number(value[channel] * 255)).join(' ');
    return `rgb(${channels} / ${number(value.a)})`;
  }
  if (variable.resolvedType === 'STRING') return JSON.stringify(value);
  if (variable.resolvedType === 'FLOAT') {
    if (variable.name.startsWith('opacity.')) return `${number(value)}%`;
    if (variable.name.startsWith('font.weight.')) return number(value);
    return `${number(value)}px`;
  }
  throw new Error(`Unsupported token: ${variable.name}`);
}

function rule(selector, declarations) {
  return `${selector} {\n${declarations.map(([key, val]) => `  ${key}: ${val};`).join('\n')}\n}\n`;
}

function tokenRule(collectionName, modeName, selector) {
  const collection = collections.find(entry => entry.name === collectionName);
  const mode = collection?.modes.find(entry => entry.name === modeName);
  if (!mode) throw new Error(`Missing mode ${collectionName}/${modeName}`);
  const entries = collection.variableIds.map(id => variables[id]);
  const names = entries.map(variableName);
  if (new Set(names).size !== names.length) throw new Error(`Duplicate names in ${collectionName}`);
  return rule(selector, entries.map((entry, i) => [names[i], cssValue(entry, mode.modeId)]));
}

function length({ unit, value }) {
  if (unit !== 'pixels' && unit !== 'percent') throw new Error(`Unsupported text unit: ${unit}`);
  return `${number(value)}${unit === 'pixels' ? 'px' : '%'}`;
}

function textRule({ name, style, bound }) {
  if (Object.keys(bound ?? {}).length) throw new Error(`Review new text bindings in ${name}`);
  const transform = { original: 'none', upper: 'uppercase' }[style.case];
  if (!transform || style.decoration !== 'none') {
    throw new Error(`Review text case and decoration in ${name}`);
  }
  return rule(`.type-${cssName(name)}`, [
    ['font-family', JSON.stringify(style.font_family)],
    ['font-size', `${number(style.font_size)}px`],
    ['font-weight', number(style.variations.wght)],
    ['line-height', length(style.line_height)],
    ['letter-spacing', length(style.letter_spacing)],
    ['text-transform', transform],
  ]);
}

const css = [
  ...selectors.map(([collection, mode, selector]) => tokenRule(collection, mode, selector)),
  ...textStyles.map(textRule),
].join('\n');
if (process.argv[2] === '--check') {
  if (readFileSync(destination, 'utf8') !== css) {
    throw new Error(`Regenerate ${destination} with node scripts/tokens.mjs`);
  }
} else {
  mkdirSync(dirname(destination), { recursive: true });
  writeFileSync(destination, css);
}
