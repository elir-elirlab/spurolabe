import type {
  CommonIR,
  IRActivityFlow,
  IRActor,
  IRBehaviorMachine,
  IRDesignDecision,
  IRFunctionElement,
  IRLocaleCatalog,
  IRPartNode,
  IRRequirement,
  IRUseCase,
} from '../types/ir'

export interface LocalizedIRBundle {
  ir: CommonIR
  activeModelLocale: string
  isLocalized: boolean
  baseLanguage: string | null
}

export interface StaleTranslationInfo {
  stale: boolean
  baseTitle: string
  baseDescription: string | null
  baseLanguage: string
}

export type LocalizableEntityKind =
  | 'requirement'
  | 'function'
  | 'component'
  | 'activity'
  | 'behavior'
  | 'state'
  | 'decision'
  | 'useCase'
  | 'actor'

function resolveActiveCatalog(
  rawIr: CommonIR,
  targetLocale: string,
): { catalog: IRLocaleCatalog; baseLanguage: string } | null {
  const loc = rawIr.localization
  if (!loc || !targetLocale) {
    return null
  }
  if (loc.base_language.toLowerCase() === targetLocale.toLowerCase()) {
    return null
  }
  const catalog = loc.locales[targetLocale]
  if (!catalog) {
    return null
  }
  return { catalog, baseLanguage: loc.base_language }
}

/**
 * Resolve a localized display name for a behavior state machine, falling back to its qname leaf.
 */
export function getLocalizedBehaviorName(
  ir: CommonIR,
  targetLocale: string,
  machine: IRBehaviorMachine,
): string {
  const active = resolveActiveCatalog(ir, targetLocale)
  const translated = active?.catalog.behaviors[machine.id]?.name?.trim()
  if (translated) {
    return translated
  }
  return machine.qname.split('::').pop() || machine.qname
}

/**
 * Project a shallow-cloned CommonIR with sidecar translations applied for `targetLocale`.
 * Falls back cleanly to base-language strings whenever an element is untranslated.
 */
// @func FUNC-UI-0002
export function applyIRLocalization(rawIr: CommonIR, targetLocale: string): LocalizedIRBundle {
  const active = resolveActiveCatalog(rawIr, targetLocale)
  if (!active) {
    return {
      ir: rawIr,
      activeModelLocale: rawIr.localization?.base_language ?? targetLocale,
      isLocalized: false,
      baseLanguage: rawIr.localization?.base_language ?? null,
    }
  }

  const { catalog, baseLanguage } = active
  const funcTitleById = new Map<string, string>()

  const functions: IRFunctionElement[] = rawIr.functions.map((fn) => {
    const entry = catalog.functions[fn.func_id]
    const nextTitle = entry?.title?.trim() || fn.title
    const nextDesc = entry?.description?.trim() ? entry.description : fn.description
    funcTitleById.set(fn.func_id, nextTitle)
    if (nextTitle === fn.title && nextDesc === fn.description) {
      return fn
    }
    return {
      ...fn,
      title: nextTitle,
      description: nextDesc,
    }
  })

  const requirements: IRRequirement[] = rawIr.requirements.map((req) => {
    const entry = catalog.requirements[req.req_id]
    if (!entry) {
      return req
    }
    const nextTitle = entry.title?.trim() || req.title
    const nextDesc = entry.description?.trim() ? entry.description : req.description
    if (nextTitle === req.title && nextDesc === req.description) {
      return req
    }
    return {
      ...req,
      title: nextTitle,
      description: nextDesc,
    }
  })

  const nodes: IRPartNode[] = rawIr.architecture.nodes.map((node) => {
    const entry = catalog.components[node.id]
    if (!entry) {
      return node
    }
    const nextName = entry.name?.trim() || node.name
    const nextDesc = entry.description?.trim() ? entry.description : node.description
    if (nextName === node.name && nextDesc === node.description) {
      return node
    }
    return {
      ...node,
      name: nextName,
      description: nextDesc,
    }
  })

  const activities: IRActivityFlow[] = rawIr.activities.map((act) => {
    const entry = catalog.activities[act.id]
    const nextName = entry?.name?.trim() || act.name
    const nextDesc = entry?.description?.trim() ? entry.description : act.description
    const labels = entry?.labels ?? {}

    const nextNodes = act.nodes.map((node) => {
      // Reuse translated Function title automatically for FUNC-linked activity nodes.
      const funcTitle = node.func_id ? funcTitleById.get(node.func_id) : undefined
      const labelOverride = labels[node.name]
      const resolvedName = funcTitle || labelOverride || node.name
      if (resolvedName === node.name) {
        return node
      }
      return {
        ...node,
        name: resolvedName,
      }
    })

    const nextEdges = act.edges.map((edge) => {
      const nextGuard = edge.guard && labels[edge.guard] ? labels[edge.guard] : edge.guard
      const nextItem =
        edge.item_label && labels[edge.item_label] ? labels[edge.item_label] : edge.item_label
      if (nextGuard === edge.guard && nextItem === edge.item_label) {
        return edge
      }
      return {
        ...edge,
        guard: nextGuard,
        item_label: nextItem,
      }
    })

    return {
      ...act,
      name: nextName,
      description: nextDesc,
      nodes: nextNodes,
      edges: nextEdges,
    }
  })

  const behaviors: IRBehaviorMachine[] = rawIr.behaviors.map((beh) => {
    const entry = catalog.behaviors[beh.id]
    if (!entry) {
      // Still allow FUNC-linked states to reuse translated function titles.
      const nextStates = beh.states.map((st) => {
        const funcTitle = st.func_id ? funcTitleById.get(st.func_id) : undefined
        return funcTitle && funcTitle !== st.name ? { ...st, name: funcTitle } : st
      })
      return { ...beh, states: nextStates }
    }

    const nextStates = beh.states.map((st) => {
      const stEntry = entry.states[st.id]
      const funcTitle = st.func_id ? funcTitleById.get(st.func_id) : undefined
      const resolvedName = stEntry?.name?.trim() || funcTitle || st.name
      return resolvedName === st.name ? st : { ...st, name: resolvedName }
    })

    const nextTransitions = beh.transitions.map((tr) => {
      const nextTrigger =
        tr.trigger && entry.transitions[tr.trigger] ? entry.transitions[tr.trigger] : tr.trigger
      const nextName = tr.name && entry.transitions[tr.name] ? entry.transitions[tr.name] : tr.name
      if (nextTrigger === tr.trigger && nextName === tr.name) {
        return tr
      }
      return {
        ...tr,
        trigger: nextTrigger,
        name: nextName,
      }
    })

    return {
      ...beh,
      states: nextStates,
      transitions: nextTransitions,
    }
  })

  const decisionCatalog = catalog.decisions ?? {}
  const decisions: IRDesignDecision[] = rawIr.decisions.map((adr) => {
    const entry = decisionCatalog[adr.adr_id]
    if (!entry) {
      return adr
    }
    const nextTitle = entry.title?.trim() || adr.title
    const nextContext = entry.context?.trim() ? entry.context : adr.context
    const nextDecision = entry.decision?.trim() ? entry.decision : adr.decision
    const nextConsequences = entry.consequences?.trim() ? entry.consequences : adr.consequences
    if (
      nextTitle === adr.title &&
      nextContext === adr.context &&
      nextDecision === adr.decision &&
      nextConsequences === adr.consequences
    ) {
      return adr
    }
    return {
      ...adr,
      title: nextTitle,
      context: nextContext,
      decision: nextDecision,
      consequences: nextConsequences,
    }
  })

  const actorCatalog = catalog.actors ?? {}
  const actors: IRActor[] = rawIr.actors.map((actor) => {
    const entry = actorCatalog[actor.id]
    if (!entry) {
      return actor
    }
    const nextName = entry.name?.trim() || actor.name
    const nextDesc = entry.description?.trim() ? entry.description : actor.description
    if (nextName === actor.name && nextDesc === actor.description) {
      return actor
    }
    return {
      ...actor,
      name: nextName,
      description: nextDesc,
    }
  })

  const ucCatalog = catalog.use_cases ?? {}
  const useCases: IRUseCase[] = rawIr.use_cases.map((uc) => {
    const entry = ucCatalog[uc.uc_id]
    if (!entry) {
      return uc
    }
    const nextTitle = entry.title?.trim() || uc.title
    const nextDesc = entry.description?.trim() ? entry.description : uc.description
    const nextObj = entry.objective?.trim() ? entry.objective : uc.objective
    if (nextTitle === uc.title && nextDesc === uc.description && nextObj === uc.objective) {
      return uc
    }
    return {
      ...uc,
      title: nextTitle,
      description: nextDesc,
      objective: nextObj,
    }
  })

  return {
    ir: {
      ...rawIr,
      requirements,
      functions,
      actors,
      use_cases: useCases,
      architecture: {
        ...rawIr.architecture,
        nodes,
      },
      activities,
      behaviors,
      decisions,
    },
    activeModelLocale: targetLocale,
    isLocalized: true,
    baseLanguage,
  }
}

/**
 * Return stale-translation metadata and original base-language text when an element is stale.
 */
// @func FUNC-UI-0002
export function getStaleInfo(
  rawIr: CommonIR,
  targetLocale: string,
  kind: LocalizableEntityKind,
  id: string,
  machineId?: string,
): StaleTranslationInfo | null {
  const active = resolveActiveCatalog(rawIr, targetLocale)
  if (!active) {
    return null
  }
  const { catalog, baseLanguage } = active

  if (kind === 'requirement') {
    const entry = catalog.requirements[id]
    if (!entry?.stale) {
      return null
    }
    const base = rawIr.requirements.find((r) => r.req_id === id)
    if (!base) {
      return null
    }
    return {
      stale: true,
      baseTitle: base.title,
      baseDescription: base.description,
      baseLanguage,
    }
  }

  if (kind === 'function') {
    const entry = catalog.functions[id]
    if (!entry?.stale) {
      return null
    }
    const base = rawIr.functions.find((f) => f.func_id === id)
    if (!base) {
      return null
    }
    return {
      stale: true,
      baseTitle: base.title,
      baseDescription: base.description,
      baseLanguage,
    }
  }

  if (kind === 'component') {
    const entry = catalog.components[id]
    if (!entry?.stale) {
      return null
    }
    const base = rawIr.architecture.nodes.find((n) => n.id === id)
    if (!base) {
      return null
    }
    return {
      stale: true,
      baseTitle: base.name,
      baseDescription: base.description,
      baseLanguage,
    }
  }

  if (kind === 'activity') {
    const entry = catalog.activities[id]
    if (!entry?.stale) {
      return null
    }
    const base = rawIr.activities.find((a) => a.id === id)
    if (!base) {
      return null
    }
    return {
      stale: true,
      baseTitle: base.name,
      baseDescription: base.description,
      baseLanguage,
    }
  }

  if (kind === 'behavior') {
    const entry = catalog.behaviors[id]
    if (!entry?.stale) {
      return null
    }
    const base = rawIr.behaviors.find((b) => b.id === id)
    if (!base) {
      return null
    }
    return {
      stale: true,
      baseTitle: base.qname.split('::').pop() || base.qname,
      baseDescription: null,
      baseLanguage,
    }
  }

  if (kind === 'state' && machineId) {
    const behEntry = catalog.behaviors[machineId]
    const stEntry = behEntry?.states[id]
    if (!stEntry?.stale) {
      return null
    }
    const baseBeh = rawIr.behaviors.find((b) => b.id === machineId)
    const baseSt = baseBeh?.states.find((s) => s.id === id)
    if (!baseSt) {
      return null
    }
    return {
      stale: true,
      baseTitle: baseSt.name,
      baseDescription: null,
      baseLanguage,
    }
  }

  if (kind === 'decision') {
    const entry = catalog.decisions?.[id]
    if (!entry?.stale) {
      return null
    }
    const base = rawIr.decisions.find((d) => d.adr_id === id)
    if (!base) {
      return null
    }
    return {
      stale: true,
      baseTitle: base.title,
      baseDescription: base.decision ?? base.context ?? null,
      baseLanguage,
    }
  }

  if (kind === 'useCase') {
    const entry = catalog.use_cases?.[id]
    if (!entry?.stale) {
      return null
    }
    const base = rawIr.use_cases.find((u) => u.uc_id === id)
    if (!base) {
      return null
    }
    return {
      stale: true,
      baseTitle: base.title,
      baseDescription: base.description ?? base.objective ?? null,
      baseLanguage,
    }
  }

  if (kind === 'actor') {
    const entry = catalog.actors?.[id]
    if (!entry?.stale) {
      return null
    }
    const base = rawIr.actors.find((a) => a.id === id)
    if (!base) {
      return null
    }
    return {
      stale: true,
      baseTitle: base.name,
      baseDescription: base.description,
      baseLanguage,
    }
  }

  return null
}
