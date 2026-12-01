function localPointer(root, reference) {
  if (typeof reference !== 'string' || !reference.startsWith('#/')) return null;
  return reference.slice(2).split('/').reduce((value, key) => {
    const decoded = key.replaceAll('~1', '/').replaceAll('~0', '~');
    return value && Object.hasOwn(value, decoded) ? value[decoded] : null;
  }, root);
}

function resolve(root, field, ancestors = []) {
  if (!field || typeof field !== 'object' || ancestors.includes(field)) return null;
  const { $ref, anyOf, oneOf, allOf, ...local } = field;
  const lineage = [...ancestors, field];
  const inherited = $ref ? resolve(root, localPointer(root, $ref), lineage) : {};
  if (!inherited) return null;
  const branchList = anyOf ?? oneOf ?? [];
  const variants = branchList.map((variant) => resolve(root, variant, lineage));
  if (variants.some((variant) => !variant)) return null;
  const scalar = variants.filter((variant) => variant.type !== 'null');
  if (scalar.length > 1 || (allOf?.length ?? 0) > 1) return null;
  const intersection = allOf?.length ? resolve(root, allOf[0], lineage) : {};
  if (!intersection) return null;
  const resolved = { ...inherited, ...intersection, ...scalar[0], ...local };
  if (variants.some((variant) => variant.type === 'null')) resolved.nullable = true;
  if (Array.isArray(resolved.type)) {
    const types = resolved.type.filter((type) => type !== 'null');
    if (types.length !== 1) return null;
    resolved.nullable = resolved.type.includes('null');
    resolved.type = types[0];
  }
  return resolved;
}

const SUPPORTED_TYPES = new Set(['string', 'number', 'integer', 'boolean']);
const primitiveChoice = (value) => value === null || ['string', 'number', 'boolean'].includes(typeof value);

export function fieldsFor(schema) {
  if (schema?.type !== 'object' || schema.oneOf || schema.anyOf || schema.allOf) return null;
  const properties = schema.properties ?? {};
  if ((schema.required ?? []).some((name) => !Object.hasOwn(properties, name))) return null;
  const fields = Object.entries(properties).map(([name, raw]) => {
    const rule = resolve(schema, raw);
    if (!rule) return null;
    const choices = rule.enum ?? (Object.hasOwn(rule, 'const') ? [rule.const] : null);
    if (choices ? !Array.isArray(choices) || !choices.length || !choices.every(primitiveChoice) : !SUPPORTED_TYPES.has(rule.type)) return null;
    const title = rule.title || name.replaceAll('_', ' ');
    return {
      name,
      label: title.charAt(0).toUpperCase() + title.slice(1),
      rule,
      choices,
      required: schema.required?.includes(name) ?? false,
    };
  });
  return fields.every(Boolean) ? fields : null;
}

export function readField(field, raw) {
  const { rule, required, choices } = field;
  if (raw === undefined || (raw === '' && !choices && rule.type !== 'string')) {
    return required ? { error: 'Enter an answer.' } : {};
  }
  if (choices) return choices.some((choice) => Object.is(choice, raw)) ? { value: raw } : { error: 'Choose a listed value.' };
  if (raw === null) return rule.nullable ? { value: null } : { error: 'Enter an answer.' };
  if (rule.type === 'boolean') return typeof raw === 'boolean' ? { value: raw } : { error: 'Choose yes or no.' };
  if (rule.type === 'number' || rule.type === 'integer') {
    const value = Number(raw);
    if (!Number.isFinite(value)) return { error: 'Enter a number.' };
    if (rule.type === 'integer' && !Number.isInteger(value)) return { error: 'Enter a whole number.' };
    if (value < rule.minimum) return { error: `Enter ${rule.minimum} or higher.` };
    if (value > rule.maximum) return { error: `Enter ${rule.maximum} or lower.` };
    if (value <= rule.exclusiveMinimum) return { error: `Enter a value above ${rule.exclusiveMinimum}.` };
    if (value >= rule.exclusiveMaximum) return { error: `Enter a value below ${rule.exclusiveMaximum}.` };
    if (rule.multipleOf > 0) {
      const units = value / rule.multipleOf;
      if (Math.abs(units - Math.round(units)) > 1e-8) return { error: `Use increments of ${rule.multipleOf}.` };
    }
    return { value };
  }
  const length = [...raw].length;
  if (length < rule.minLength) return { error: `Enter at least ${rule.minLength} characters.` };
  if (length > rule.maxLength) return { error: `Enter no more than ${rule.maxLength} characters.` };
  if (rule.pattern) {
    try {
      if (!new RegExp(rule.pattern, 'u').test(raw)) {
        return { error: raw.trim() ? 'Check the format and try again.' : 'Enter an answer.' };
      }
    } catch {
      return { error: 'Open this form on the platform to enter this value.' };
    }
  }
  return { value: raw };
}

export function answerFor(fields, draft) {
  const entries = [];
  const problems = [];
  for (const field of fields) {
    const raw = Object.hasOwn(draft, field.name) ? draft[field.name] : undefined;
    const answer = readField(field, raw);
    if (answer.error) problems.push([field.name, answer.error]);
    else if (Object.hasOwn(answer, 'value')) entries.push([field.name, answer.value]);
  }
  return { data: Object.fromEntries(entries), errors: Object.fromEntries(problems) };
}
