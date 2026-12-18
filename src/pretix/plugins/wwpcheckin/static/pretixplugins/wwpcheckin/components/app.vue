<script setup lang="ts">
import { ref, computed, nextTick, watch, onMounted, onUnmounted } from 'vue'
import { api } from '../api'
import type { CheckinList, ItemCategory, Position, RedeemResponse, AnswerQuestion } from '../api'
import {
	STRINGS,
	i18nstringLocalize,
	formatSubevent,
	formatSubeventDate,
	formatAnswer,
	getSubeventTiming,
} from '../i18n'
import type { SubEvent } from '../i18n'
import { groupOrderTickets, isHiddenWwpProduct } from '../orderGroups'

import CheckinlistSelect from './checkinlist-select.vue'
import OrderTicketGroup from './order-ticket-group.vue'
import Datefield from './datefield.vue'
import Timefield from './timefield.vue'
import Datetimefield from './datetimefield.vue'

const props = defineProps<{
	eventName?: string
}>()

const COUNTRIES = JSON.parse(document.querySelector('#countries')?.textContent ?? '[]')

const answers = ref<Record<string, string>>({})

// Checkin list selection
const checkinlist = ref<CheckinList | null>(null)

function selectList (list: CheckinList) {
	checkinlist.value = list
	location.hash = '#' + list.id
	keyboardUnlocked.value = false
	ensureCategories()
	// Soft keyboard only opens from a real user gesture — show unlock if needed after mount
	nextTick(() => {
		refocus()
	})
}

const categories = ref<ItemCategory[]>([])
let categoriesLoaded = false

async function ensureCategories () {
	if (categoriesLoaded) return
	try {
		const data = await api.fetchCategories()
		categories.value = data.results || []
		categoriesLoaded = true
	} catch {
		categories.value = []
	}
}

// WWP check-in is entry-only
const type = ref<'entry'>('entry')

// Visible text input — mobile soft keyboard only opens from a user gesture
const inputEl = ref<HTMLInputElement>()
const query = ref('')
const keyboardUnlocked = ref(false)

function canStealFocus (): boolean {
	// Keep focus in unpaid/questions modals; otherwise scanners must always hit the capture field
	if (showUnpaidModal.value || showQuestionsModal.value) return false
	const active = document.activeElement as HTMLElement | null
	if (!active || active === inputEl.value) return true
	const tag = active.nodeName?.toLowerCase()
	if ((tag === 'input' || tag === 'textarea' || tag === 'select') && active !== inputEl.value) {
		return false
	}
	return true
}

function focusCaptureField (): boolean {
	const el = inputEl.value
	if (!el || !canStealFocus()) return false
	el.focus()
	return document.activeElement === el
}

function unlockKeyboard (e?: Event) {
	// Must run synchronously inside pointer/touch/click for iOS/Android keyboard
	keyboardUnlocked.value = true
	const el = inputEl.value
	if (!el) return
	el.focus()
	// Some Android WebViews need a click() nudge inside the same gesture
	try {
		el.click()
	} catch {
		/* ignore */
	}
	e?.preventDefault?.()
}

function refocus () {
	if (!checkinlist.value || !canStealFocus()) return
	if (!keyboardUnlocked.value) return
	// Prefer sync focus when called from a user gesture (pointerup)
	if (focusCaptureField()) return
	nextTick(() => {
		focusCaptureField()
	})
}

watch(checkinlist, (list) => {
	if (list) {
		keyboardUnlocked.value = false
	}
})

function inputKeyup (e: KeyboardEvent) {
	if (e.key === 'Enter') {
		lookupTicket()
	} else if (query.value === '') {
		clear()
	}
}

function globalKeydown (e: KeyboardEvent | Event) {
	if (!(e instanceof KeyboardEvent)) {
		refocus()
		return
	}

	if (document.activeElement?.classList.contains('searchresult')) {
		if (e.key === 'ArrowDown') {
			(document.activeElement.nextElementSibling as HTMLElement)?.focus()
			e.preventDefault()
			return
		}
		if (e.key === 'ArrowUp') {
			(document.activeElement.previousElementSibling as HTMLElement)?.focus()
			e.preventDefault()
			return
		}
	}

	const nodeName = document.activeElement?.nodeName?.toLowerCase()
	if (nodeName !== 'input' && nodeName !== 'textarea') {
		if (e.key?.match(/^[a-z0-9A-Z+/=<>#]$/)) {
			query.value = ''
			refocus()
		}
	}
}

// Check/redeem
const checkLoading = ref(false)
const checkError = ref<string | null>(null)
const checkResult = ref<RedeemResponse | null>(null)

const checkResultAddons = computed(() => {
	if (!checkResult.value?.position?.addons) return ''
	return checkResult.value.position.addons
		.filter((addon) => {
			const name = addon.item.internal_name || i18nstringLocalize(addon.item.name)
			return !/^borg\s*€?\s*(5|10)/i.test(String(name).trim())
		})
		.map((addon) => {
			if (addon.variation) {
				return `+ ${addon.item.internal_name || i18nstringLocalize(addon.item.name)} – ${i18nstringLocalize(addon.variation.value)}`
			}
			return '+ ' + (addon.item.internal_name || i18nstringLocalize(addon.item.name))
		})
		.join('\n')
})

const checkResultSubevent = computed(() => formatSubevent(checkResult.value?.position?.subevent))

const checkResultItemvar = computed(() => {
	if (!checkResult.value?.position) return ''
	if (checkResult.value.position.variation) {
		return `${i18nstringLocalize(checkResult.value.position.item.name)} – ${i18nstringLocalize(checkResult.value.position.variation.value)}`
	}
	return i18nstringLocalize(checkResult.value.position.item.name)
})

const checkResultText = computed(() => {
	if (!checkResult.value) return ''
	if (checkResult.value.status === 'ok') {
		return STRINGS['result.ok']
	} else if (checkResult.value.status === 'incomplete') {
		return STRINGS['result.questions']
	} else if (checkResult.value.reason && STRINGS['result.' + checkResult.value.reason]) {
		return STRINGS['result.' + checkResult.value.reason]
	}
	return checkResult.value.reason ?? ''
})

const checkResultColor = computed(() => {
	if (!checkResult.value) return ''
	if (checkResult.value.status === 'ok') return 'green'
	if (checkResult.value.status === 'incomplete') return 'purple'
	if (checkResult.value.reason === 'already_redeemed') return 'orange'
	return 'red'
})

// Modals
const showUnpaidModal = ref(false)
const showQuestionsModal = ref(false)
const questionsModalEl = ref<HTMLFormElement>()

function answerSetM (qid: string, opid: string, checked: boolean) {
	let arr = answers.value[qid] ? answers.value[qid].split(',') : []
	if (checked && !arr.includes(opid)) {
		arr.push(opid)
	} else if (!checked) {
		arr = arr.filter(o => opid !== o)
	}
	answers.value[qid] = arr.join(',')
}

// Ticket lookup (codes only — no free-text search)
const lookupLoading = ref(false)
const lookupError = ref<string | null>(null)

// Order tickets (WWP feature)
const orderTickets = ref<Position[] | null>(null)
const orderCode = ref<string | null>(null)
const orderLoading = ref(false)
const checkAllLoading = ref(false)
const pendingCheckSecret = ref<string | null>(null)

const visibleOrderTickets = computed(() => {
	if (!orderTickets.value) return []
	return orderTickets.value.filter(p => !isHiddenWwpProduct(p))
})

const uncheckedOrderTickets = computed(() => {
	return visibleOrderTickets.value.filter(p => !p.checkins?.length)
})

const checkedInOrderTickets = computed(() => {
	return visibleOrderTickets.value.filter(p => !!p.checkins?.length)
})

const orderAlreadyUsedAlert = computed(() => {
	const checked = checkedInOrderTickets.value.length
	const visible = visibleOrderTickets.value.length
	if (!checked || !visible) return null
	return {
		all: checked >= visible,
		count: checked,
		total: visible,
		title: checked >= visible
			? STRINGS['order.already_used']
			: STRINGS['order.already_used_partial'],
	}
})

const groupedOrder = computed(() => {
	if (!orderTickets.value?.length) {
		return { ticketGroups: [], upsellCategories: [] }
	}
	return groupOrderTickets(orderTickets.value, categories.value)
})

const orderSubeventAlert = computed(() => {
	if (!orderTickets.value?.length) return null

	const byKey = new Map<string, { subevent: SubEvent; timing: 'future' | 'past' }>()
	for (const p of orderTickets.value) {
		const se = p.subevent
		if (!se?.date_from) continue
		const timing = getSubeventTiming(se)
		if (timing === 'current') continue
		const key = String(se.id ?? `${i18nstringLocalize(se.name)}|${se.date_from}|${se.date_to ?? ''}`)
		if (!byKey.has(key)) {
			byKey.set(key, { subevent: se, timing })
		}
	}

	const items = [...byKey.values()]
	if (!items.length) return null

	const hasFuture = items.some(i => i.timing === 'future')
	const hasPast = items.some(i => i.timing === 'past')
	let title = STRINGS['order.subevent_mixed']
	if (hasFuture && !hasPast) title = STRINGS['order.subevent_future']
	else if (hasPast && !hasFuture) title = STRINGS['order.subevent_past']

	return {
		title,
		tone: hasFuture && hasPast ? 'mixed' : hasFuture ? 'future' : 'past',
		items: items.map(({ subevent, timing }) => ({
			timing,
			name: i18nstringLocalize(subevent.name),
			date: formatSubeventDate(subevent),
		})),
	}
})

const orderCheckinTexts = computed(() => {
	if (!orderTickets.value?.length) return [] as string[]
	const seen = new Set<string>()
	const texts: string[] = []
	const add = (value?: string | null) => {
		const text = (value || '').trim()
		if (!text || seen.has(text)) return
		seen.add(text)
		texts.push(text)
	}
	for (const p of orderTickets.value) {
		if (p.checkin_texts?.length) {
			for (const t of p.checkin_texts) add(t)
			continue
		}
		// Fallback for older API responses
		add(p.order__checkin_text)
		add(p.variation?.checkin_text)
		add(typeof p.item === 'object' ? p.item.checkin_text : null)
	}
	return texts
})

const orderRequiresAttention = computed(() => {
	if (!orderTickets.value?.length) return false
	return orderTickets.value.some(p => !!p.require_attention)
})

async function loadOrderTickets (code: string) {
	orderLoading.value = true
	orderTickets.value = null
	orderCode.value = code
	checkResult.value = null
	lookupError.value = null

	try {
		await ensureCategories()
		const data = await api.searchOrderPositions(checkinlist.value!.id, code)
		orderLoading.value = false
		if (data.results) {
			orderTickets.value = data.results
		} else {
			lookupError.value = STRINGS['input.invalid']
			orderTickets.value = []
		}
		refocus()
	} catch (e) {
		orderLoading.value = false
		orderTickets.value = []
		lookupError.value = String(e)
		refocus()
	}
}

async function refreshOrderTickets () {
	if (!orderCode.value || !checkinlist.value) return
	try {
		const data = await api.searchOrderPositions(checkinlist.value.id, orderCode.value)
		if (data.results) {
			orderTickets.value = data.results
		}
	} catch {
		// keep existing list on refresh failure
	}
}

function closeOrderIfFullyCheckedIn () {
	if (!orderTickets.value?.length) return
	const remaining = orderTickets.value.filter(p => !p.checkins?.length && !isHiddenWwpProduct(p))
	if (!remaining.length) {
		clear()
	}
}

async function lookupTicket () {
	const ticketCode = query.value.trim()
	if (!ticketCode) return

	checkResult.value = null
	orderTickets.value = null
	orderCode.value = null
	lookupLoading.value = true
	lookupError.value = null
	answers.value = {}

	try {
		const data = await api.searchPositions(checkinlist.value!.id, ticketCode)

		const exactSecret = data.results?.find(p => p.secret === ticketCode)
		if (exactSecret) {
			query.value = ''
			lookupLoading.value = false
			await loadOrderTickets(exactSecret.order)
			return
		}

		// Allow looking up by order code (bestelcode)
		const codeUpper = ticketCode.toUpperCase()
		const exactOrder = data.results?.find(p => p.order.toUpperCase() === codeUpper)
		if (exactOrder) {
			query.value = ''
			lookupLoading.value = false
			await loadOrderTickets(exactOrder.order)
			return
		}

		const sameOrder = data.results?.length
			? new Set(data.results.map(p => p.order.toUpperCase()))
			: null
		if (sameOrder?.size === 1 && data.results![0].order.toUpperCase().startsWith(codeUpper)) {
			query.value = ''
			lookupLoading.value = false
			await loadOrderTickets(data.results![0].order)
			return
		}

		// Exact order-code search (brand filter)
		const orderData = await api.searchOrderPositions(checkinlist.value!.id, ticketCode)
		if (orderData.results?.length) {
			query.value = ''
			lookupLoading.value = false
			await loadOrderTickets(orderData.results[0].order)
			return
		}

		query.value = ''
		lookupLoading.value = false
		lookupError.value = STRINGS['input.invalid']
		refocus()
	} catch (e) {
		lookupLoading.value = false
		query.value = ''
		lookupError.value = String(e)
		refocus()
	}
}

async function check (
	id: string,
	ignoreUnpaid: boolean,
	keepAnswers: boolean,
	fallbackToSearch: boolean,
	untrusted: boolean
) {
	if (!keepAnswers) {
		answers.value = {}
	} else if (showQuestionsModal.value) {
		if (!questionsModalEl.value?.reportValidity()) return
	}

	pendingCheckSecret.value = id
	showUnpaidModal.value = false
	showQuestionsModal.value = false
	checkLoading.value = true
	checkError.value = null
	checkResult.value = {} as RedeemResponse

	try {
		const data = await api.redeemPosition(
			checkinlist.value!.id,
			id,
			{
				questions_supported: true,
				canceled_supported: true,
				ignore_unpaid: ignoreUnpaid,
				type: type.value,
				answers: answers.value,
			},
			untrusted
		)

		checkLoading.value = false
		checkResult.value = data

		if (checkinlist.value?.include_pending && data.status === 'error' && data.reason === 'unpaid') {
			showUnpaidModal.value = true
			nextTick(() => {
				document.querySelector<HTMLButtonElement>('.modal-unpaid .btn-primary')?.focus()
			})
		} else if (data.status === 'incomplete' && data.questions) {
			showQuestionsModal.value = true
			for (const q of data.questions) {
				if (!answers.value[q.id.toString()]) {
					answers.value[q.id.toString()] = ''
				}
				;(q as AnswerQuestion).question = i18nstringLocalize(q.question)
				for (const o of q.options) {
					;(o as { answer: string }).answer = i18nstringLocalize(o.answer)
				}
			}
			nextTick(() => {
				document.querySelector<HTMLElement>('.modal-questions input, .modal-questions select, .modal-questions textarea')?.focus()
			})
		} else if (data.status === 'error' && data.reason === 'invalid' && fallbackToSearch) {
			lookupError.value = STRINGS['input.invalid']
			refocus()
		} else {
			await refreshOrderTickets()
			closeOrderIfFullyCheckedIn()
			refocus()
		}
	} catch (e) {
		checkLoading.value = false
		checkResult.value = {} as RedeemResponse
		checkError.value = String(e)
		refocus()
	}
}

async function checkGroup (positions: Position[]) {
	await checkAll(positions)
}

async function checkAll (positions?: Position[]) {
	// @click passes a MouseEvent if called as checkAll without (); only use real position arrays
	const tickets = Array.isArray(positions) ? positions : uncheckedOrderTickets.value
	if (!tickets.length || !checkinlist.value) return

	checkAllLoading.value = true
	checkError.value = null
	checkResult.value = null

	let lastResult: RedeemResponse | null = null

	for (const position of tickets) {
		try {
			const data = await api.redeemPosition(
				checkinlist.value.id,
				position.secret,
				{
					questions_supported: true,
					canceled_supported: true,
					ignore_unpaid: false,
					type: type.value,
					answers: {},
				},
				false
			)
			lastResult = data

			if (data.status === 'incomplete' && data.questions) {
				// Stop and let the user answer questions for this ticket
				checkAllLoading.value = false
				checkResult.value = data
				pendingCheckSecret.value = position.secret
				showQuestionsModal.value = true
				for (const q of data.questions) {
					if (!answers.value[q.id.toString()]) {
						answers.value[q.id.toString()] = ''
					}
					;(q as AnswerQuestion).question = i18nstringLocalize(q.question)
					for (const o of q.options) {
						;(o as { answer: string }).answer = i18nstringLocalize(o.answer)
					}
				}
				await refreshOrderTickets()
				nextTick(() => {
					document.querySelector<HTMLElement>('.modal-questions input, .modal-questions select, .modal-questions textarea')?.focus()
				})
				return
			}

			if (checkinlist.value.include_pending && data.status === 'error' && data.reason === 'unpaid') {
				checkAllLoading.value = false
				checkResult.value = data
				pendingCheckSecret.value = position.secret
				showUnpaidModal.value = true
				await refreshOrderTickets()
				nextTick(() => {
					document.querySelector<HTMLButtonElement>('.modal-unpaid .btn-primary')?.focus()
				})
				return
			}
		} catch (e) {
			checkAllLoading.value = false
			checkError.value = String(e)
			await refreshOrderTickets()
			refocus()
			return
		}
	}

	checkAllLoading.value = false
	checkResult.value = lastResult
	await refreshOrderTickets()
	closeOrderIfFullyCheckedIn()
	refocus()
}

function clear () {
	query.value = ''
	lookupLoading.value = false
	lookupError.value = null
	checkLoading.value = false
	checkError.value = null
	checkResult.value = null
	showUnpaidModal.value = false
	showQuestionsModal.value = false
	answers.value = {}
	orderTickets.value = null
	orderCode.value = null
	orderLoading.value = false
	checkAllLoading.value = false
	pendingCheckSecret.value = null
	if (keyboardUnlocked.value) {
		refocus()
	}
}

function keepScannerFocused (e: Event) {
	if (!keyboardUnlocked.value) return
	const target = e.target as HTMLElement | null
	if (!target) {
		focusCaptureField()
		return
	}
	// Allow interacting with modal fields
	if (showUnpaidModal.value || showQuestionsModal.value) return
	const tag = target.nodeName?.toLowerCase()
	if (tag === 'input' || tag === 'textarea' || tag === 'select') {
		if (target !== inputEl.value) return
	}
	// Sync focus inside the gesture so the soft keyboard can stay/reopen
	focusCaptureField()
}

onMounted(() => {
	window.addEventListener('focus', globalKeydown)
	document.addEventListener('visibilitychange', globalKeydown)
	document.addEventListener('keydown', globalKeydown)
	document.addEventListener('pointerup', keepScannerFocused)
})

onUnmounted(() => {
	window.removeEventListener('focus', globalKeydown)
	document.removeEventListener('visibilitychange', globalKeydown)
	document.removeEventListener('keydown', globalKeydown)
	document.removeEventListener('pointerup', keepScannerFocused)
})
</script>
<template lang="pug">
.container
	h1 {{ props.eventName }}
		small.wwp-badge  {{ STRINGS['wwp.badge'] }}

	CheckinlistSelect(v-if="!checkinlist", @selected="selectList")

	.scan-capture(v-if="checkinlist")
		button.btn.btn-primary.btn-lg.btn-block.keyboard-unlock(
			v-if="!keyboardUnlocked",
			type="button",
			@pointerdown="unlockKeyboard",
			@click="unlockKeyboard"
		)
			span.fa.fa-barcode
			|  {{ STRINGS['input.unlock_keyboard'] }}
		input.form-control.input-lg.scan-input(
			ref="inputEl",
			v-model="query",
			type="text",
			autocomplete="off",
			autocorrect="off",
			autocapitalize="characters",
			spellcheck="false",
			inputmode="text",
			enterkeyhint="go",
			:placeholder="STRINGS['input.placeholder']",
			:aria-label="STRINGS['input.placeholder']",
			@keyup="inputKeyup",
			@focus="keyboardUnlocked = true"
		)

	.panel.panel-primary.check-result(v-if="checkResult !== null && !orderTickets")
		.panel-heading
			a.pull-right(href="#", tabindex="-1", @click.prevent="clear")
				span.fa.fa-close
			h3.panel-title {{ STRINGS['check.headline'] }}
		.panel-body.text-center(v-if="checkLoading")
			span.fa.fa-4x.fa-cog.fa-spin.loading-icon
		.panel-body.text-center(v-else-if="checkError") {{ checkError }}
		.check-result-status(:class="'check-result-' + checkResultColor")
			.check-result-text {{ checkResultText }}
			.check-result-item {{ checkResultItemvar }}
			.check-result-reason(v-if="checkResult.reason_explanation") {{ checkResult.reason_explanation }}
		.attention(v-if="checkResult && checkResult.require_attention")
			span.fa.fa-warning
			| {{ STRINGS['check.attention'] }}
		.panel-body(v-if="checkResult.position")
			.details
				code {{ checkResult.position.order }}-{{ checkResult.position.positionid }}
				h4 {{ checkResult.position.attendee_name }}
				.addons(v-if="checkResultAddons") {{ checkResultAddons }}
				span(v-if="checkResultSubevent") {{ checkResultSubevent }}
					br
				span.secret {{ checkResult.position.secret }}
				span(v-if="checkResult.position.seat")
					br
					| {{ checkResult.position.seat.name }}
				span(v-for="a in checkResult.position.answers")
					span(v-if="a.question.show_during_checkin")
						br
						strong {{ i18nstringLocalize(a.question.question) }}:
						|  {{ formatAnswer(a.answer, a.question) }}
				strong(v-for="t in checkResult.checkin_texts")
					br
					| {{ t }}

	.panel.panel-primary.order-tickets(v-else-if="orderTickets !== null || orderLoading")
		.panel-heading
			a.pull-right(href="#", tabindex="-1", @click.prevent="clear")
				span.fa.fa-close
			h3.panel-title
				| {{ STRINGS['order.headline'] }}
				span(v-if="orderCode")  · {{ orderCode }}
		.order-alerts(v-if="!orderLoading && orderTickets && orderTickets.length")
			.order-subevent-alert(
				v-if="orderSubeventAlert",
				:class="'order-subevent-alert-' + orderSubeventAlert.tone",
				role="alert"
			)
				strong
					span.fa.fa-warning
					|  {{ orderSubeventAlert.title }}
				ul
					li(v-for="(item, idx) in orderSubeventAlert.items", :key="idx")
						| {{ item.name }}
						span  · {{ item.date }}
			.order-already-used-box(
				v-if="orderAlreadyUsedAlert",
				role="alert"
			)
				span.fa.fa-ban
				|  {{ orderAlreadyUsedAlert.title }}
				span.order-already-used-count(v-if="!orderAlreadyUsedAlert.all")
					|  ({{ orderAlreadyUsedAlert.count }}/{{ orderAlreadyUsedAlert.total }})
			.order-checkin-text-box(
				v-if="orderCheckinTexts.length || orderRequiresAttention",
				role="alert"
			)
				.order-checkin-text-attention(v-if="orderRequiresAttention")
					span.fa.fa-warning
					|  {{ STRINGS['check.attention'] }}
				p.order-checkin-text(v-for="(text, idx) in orderCheckinTexts", :key="idx") {{ text }}
		.panel-body.order-actions(v-if="!orderLoading && orderTickets && orderTickets.length")
			.check-result-flash(v-if="checkResult", :class="'check-result-' + checkResultColor")
				| {{ checkResultText }}
				span(v-if="checkResultItemvar")  — {{ checkResultItemvar }}
			button.btn.btn-success.btn-lg.btn-block(
				v-if="uncheckedOrderTickets.length",
				type="button",
				:disabled="checkAllLoading || checkLoading",
				@click="checkAll()"
			)
				span.fa.fa-check-square-o
				|  {{ STRINGS['order.check_all'] }}
				|  ({{ uncheckedOrderTickets.length }})
			p.text-muted.text-center(v-else)
				span.fa.fa-check
				|  {{ STRINGS['order.done'] }}
		.panel-body.text-center(v-if="orderLoading || checkAllLoading")
			span.fa.fa-4x.fa-cog.fa-spin.loading-icon
			p(v-if="checkAllLoading") {{ STRINGS['order.checking_all'] }}
		template(v-else-if="orderTickets")
			.order-ticket-sections(v-if="orderTickets.length")
				OrderTicketGroup(
					v-for="g in groupedOrder.ticketGroups",
					:key="g.key",
					:group="g",
					@selected="(p) => check(p.secret, false, false, false, false)",
					@check-group="checkGroup"
				)
				.order-upselling(v-if="groupedOrder.upsellCategories.length")
					h4.order-upselling-title {{ STRINGS['order.upselling'] }}
					.order-upselling-category(v-for="cat in groupedOrder.upsellCategories", :key="cat.key")
						h5.order-upselling-category-name {{ cat.categoryName }}
						OrderTicketGroup(
							v-for="g in cat.groups",
							:key="g.key",
							:group="g",
							@selected="(p) => check(p.secret, false, false, false, false)",
							@check-group="checkGroup"
						)
			p.list-group-item.text-center(v-if="!orderTickets.length")
				| {{ STRINGS['results.none'] }}

	.panel.panel-primary(v-else-if="lookupLoading || lookupError")
		.panel-heading
			a.pull-right(href="#", tabindex="-1", @click.prevent="clear")
				span.fa.fa-close
			h3.panel-title {{ STRINGS['check.headline'] }}
		.panel-body.text-center(v-if="lookupLoading")
			span.fa.fa-4x.fa-cog.fa-spin.loading-icon
		.check-result-status.check-result-red(v-else)
			.check-result-text {{ lookupError }}

	.modal.modal-unpaid.fade(:class="{ in: showUnpaidModal }", tabindex="-1", role="dialog")
		.modal-dialog(role="document")
			.modal-content(v-if="checkResult && checkResult.position")
				.modal-header
					button.close(type="button", @click="showUnpaidModal = false")
						span.fa.fa-close
					h4.modal-title {{ STRINGS['modal.unpaid.head'] }}
				.modal-body
					p {{ STRINGS['modal.unpaid.text'] }}
				.modal-footer
					button.btn.btn-primary.pull-right(
						type="button",
						@click="check(pendingCheckSecret || checkResult.position.secret, true, false, false, true)"
					) {{ STRINGS['modal.continue'] }}
					button.btn.btn-default(type="button", @click="showUnpaidModal = false")
						| {{ STRINGS['modal.cancel'] }}

	form.modal.modal-questions.fade(
		ref="questionsModalEl",
		:class="{ in: showQuestionsModal }",
		tabindex="-1",
		role="dialog"
	)
		.modal-dialog(role="document")
			.modal-content(v-if="checkResult && checkResult.questions")
				.modal-header
					button.close(type="button", @click="showQuestionsModal = false")
						span.fa.fa-close
					h4.modal-title {{ STRINGS['modal.questions'] }}
				.modal-body
					div(
						v-for="q in checkResult.questions",
						:class="q.type === 'M' ? '' : (q.type === 'B' ? 'checkbox' : 'form-group')"
					)
						label(v-if="q.type !== 'B'", :for="'q_' + q.id")
							| {{ q.question }}
							| {{ q.required ? ' *' : '' }}

						textarea.form-control(
							v-if="q.type === 'T'",
							:id="'q_' + q.id",
							v-model="answers[q.id.toString()]",
							:required="q.required"
						)
						input.form-control(
							v-else-if="q.type === 'N'",
							:id="'q_' + q.id",
							v-model="answers[q.id.toString()]",
							type="number",
							:required="q.required"
						)
						Datefield(
							v-else-if="q.type === 'D'",
							:id="'q_' + q.id",
							v-model="answers[q.id.toString()]",
							:required="q.required"
						)
						Timefield(
							v-else-if="q.type === 'H'",
							:id="'q_' + q.id",
							v-model="answers[q.id.toString()]",
							:required="q.required"
						)
						Datetimefield(
							v-else-if="q.type === 'W'",
							:id="'q_' + q.id",
							v-model="answers[q.id.toString()]",
							:required="q.required"
						)
						select.form-control(
							v-else-if="q.type === 'C'",
							:id="'q_' + q.id",
							v-model="answers[q.id.toString()]",
							:required="q.required"
						)
							option(v-if="!q.required")
							option(v-for="op in q.options", :value="op.id.toString()") {{ op.answer }}
						div(v-else-if="q.type === 'F'")
							em file input not supported
						div(v-else-if="q.type === 'M'")
							.checkbox(v-for="op in q.options")
								label
									input(
										type="checkbox",
										:checked="answers[q.id.toString()] && answers[q.id.toString()].split(',').includes(op.id.toString())",
										@input="answerSetM(q.id.toString(), op.id.toString(), $event.target.checked)"
									)
									|  {{ op.answer }}
						label(v-else-if="q.type === 'B'")
							input(
								type="checkbox",
								:checked="answers[q.id.toString()] === 'true'",
								:required="q.required",
								@input="answers[q.id.toString()] = $event.target.checked.toString()"
							)
							|  {{ q.question }}
							| {{ q.required ? ' *' : '' }}
						select.form-control(
							v-else-if="q.type === 'CC'",
							:id="'q_' + q.id",
							v-model="answers[q.id.toString()]",
							:required="q.required"
						)
							option(v-if="!q.required")
							option(v-for="op in COUNTRIES", :value="op.key") {{ op.value }}
						input.form-control(
							v-else,
							:id="'q_' + q.id",
							v-model="answers[q.id.toString()]",
							:required="q.required"
						)
				.modal-footer
					button.btn.btn-primary.pull-right(
						type="button",
						@click="check(pendingCheckSecret || checkResult.position.secret, true, true, false, false)"
					) {{ STRINGS['modal.continue'] }}
					button.btn.btn-default(type="button", @click="showQuestionsModal = false")
						| {{ STRINGS['modal.cancel'] }}
</template>
