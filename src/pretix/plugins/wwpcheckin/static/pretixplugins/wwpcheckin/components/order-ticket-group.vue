<script setup lang="ts">
import { computed } from 'vue'
import type { Position } from '../api'
import type { TicketGroup } from '../orderGroups'
import { STRINGS, i18nstringLocalize, getSubeventTiming } from '../i18n'

const props = defineProps<{
	group: TicketGroup
}>()

const emit = defineEmits<{
	selected: [position: Position]
	checkGroup: [positions: Position[]]
}>()

const title = computed(() => {
	if (props.group.variationName) {
		return `${props.group.itemName} – ${props.group.variationName}`
	}
	return props.group.itemName
})

const allRedeemed = computed(() => props.group.unchecked.length === 0)

function isOutOfSlot (position: Position): boolean {
	if (!position.subevent?.date_from) return false
	return getSubeventTiming(position.subevent) !== 'current'
}

const groupOutOfSlot = computed(() => {
	const positions = props.group.unchecked.length
		? props.group.unchecked
		: props.group.lines.map(l => l.position)
	return positions.some(isOutOfSlot)
})

const groupStatusClass = computed(() => {
	if (allRedeemed.value) return 'status-redeemed'
	if (groupOutOfSlot.value) return 'status-out_of_slot'
	return 'status-p'
})

const groupStatusLabel = computed(() => {
	if (allRedeemed.value) return STRINGS['status.redeemed']
	if (groupOutOfSlot.value) return STRINGS['status.out_of_slot']
	return STRINGS['status.p']
})

/** Bundle identical add-ons across tickets in this group */
const bundledAddons = computed(() => {
	const map = new Map<string, {
		key: string
		label: string
		count: number
		unchecked: Position[]
		allRedeemed: boolean
		outOfSlot: boolean
	}>()

	for (const line of props.group.lines) {
		for (const addon of line.addons) {
			const itemId = addon.item.id ?? i18nstringLocalize(addon.item.name)
			const varId = addon.variation?.id ?? (addon.variation ? i18nstringLocalize(addon.variation.value) : '')
			const key = `${itemId}::${varId}`
			const name = addon.item.internal_name || i18nstringLocalize(addon.item.name)
			const label = addon.variation
				? `${name} – ${i18nstringLocalize(addon.variation.value)}`
				: name
			let entry = map.get(key)
			if (!entry) {
				entry = { key, label, count: 0, unchecked: [], allRedeemed: true, outOfSlot: false }
				map.set(key, entry)
			}
			entry.count++
			if (isOutOfSlot(addon) || isOutOfSlot(line.position)) {
				entry.outOfSlot = true
			}
			if (addon.checkins?.length) {
				// keep allRedeemed true only if every one is redeemed
			} else {
				entry.allRedeemed = false
				entry.unchecked.push(addon)
			}
		}
	}
	return [...map.values()]
})

function addonStatusClass (addon: { allRedeemed: boolean; outOfSlot: boolean }): string {
	if (addon.allRedeemed) return 'status-redeemed'
	if (addon.outOfSlot) return 'status-out_of_slot'
	return 'status-p'
}

function addonStatusLabel (addon: { allRedeemed: boolean; outOfSlot: boolean }): string {
	if (addon.allRedeemed) return STRINGS['status.redeemed']
	if (addon.outOfSlot) return STRINGS['status.out_of_slot']
	return STRINGS['status.p']
}

function activateGroup () {
	if (props.group.unchecked.length) {
		emit('checkGroup', props.group.unchecked)
	} else if (props.group.lines[0]) {
		emit('selected', props.group.lines[0].position)
	}
}

function activateAddon (unchecked: Position[], sample?: Position) {
	if (unchecked.length) {
		emit('checkGroup', unchecked)
	} else if (sample) {
		emit('selected', sample)
	}
}

function addonSample (key: string): Position | undefined {
	for (const line of props.group.lines) {
		for (const addon of line.addons) {
			const itemId = addon.item.id ?? i18nstringLocalize(addon.item.name)
			const varId = addon.variation?.id ?? (addon.variation ? i18nstringLocalize(addon.variation.value) : '')
			if (`${itemId}::${varId}` === key) return addon
		}
	}
	return undefined
}
</script>
<template lang="pug">
.order-ticket-group(:class="{ 'is-redeemed': allRedeemed, 'is-out-of-slot': !allRedeemed && groupOutOfSlot }")
	a.order-ticket-group-main(href="#", @click.prevent="activateGroup")
		.order-ticket-group-title
			span.order-ticket-group-qty {{ group.count }}x
			|  {{ title }}
		.order-ticket-group-meta
			.status(:class="groupStatusClass") {{ groupStatusLabel }}
	.order-ticket-addons(v-if="bundledAddons.length")
		.order-ticket-addons-label {{ STRINGS['order.addons'] }}
		a.order-ticket-addon(
			v-for="addon in bundledAddons",
			:key="addon.key",
			href="#",
			:class="{ redeemed: addon.allRedeemed, 'out-of-slot': !addon.allRedeemed && addon.outOfSlot }",
			@click.prevent="activateAddon(addon.unchecked, addonSample(addon.key))"
		)
			span.addon-name
				span.addon-qty {{ addon.count }}x
				|  {{ addon.label }}
			span.status(:class="addonStatusClass(addon)") {{ addonStatusLabel(addon) }}
</template>
