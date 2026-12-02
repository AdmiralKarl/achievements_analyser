import { scaleLinear, select, zoom, zoomIdentity, type D3ZoomEvent, type ZoomTransform } from 'd3'
import { computed, onBeforeUnmount, ref, watch, type Ref } from 'vue'

/**
 * Zoom (d3-zoom) of a chart along its percentage axis from 0 to 100: dragging pans, Ctrl + mouse wheel or pinch
 * zooms, plus functions for buttons. Without Ctrl the wheel scrolls the page as usual. Only the axis is stretched; the
 * chart draws itself with the scale `x`. Panning stops at 0 % and 100 %, and a resize keeps the shown range.
 */
export function useAxisZoom(options: {
  /** The chart's element; it may come and go (e.g. a switch to a table), the zoom stays */
  svg: Ref<SVGSVGElement | null>
  /** Width and height of the chart in px, and the space left and right of the plot */
  width: Ref<number>
  height: number
  left: number
  right: number
  maxZoom: number
}) {
  const { svg, width, height, left, right, maxZoom } = options

  const baseX = computed(() => scaleLinear().domain([0, 100]).range([left, width.value - right]))
  const transform = ref<ZoomTransform>(zoomIdentity) as Ref<ZoomTransform>
  const x = computed(() => transform.value.rescaleX(baseX.value))
  /** The shown range in percent */
  const domain = computed(() => x.value.domain() as [number, number])
  const zoomed = computed(() => transform.value.k > 1)
  const atMaximum = computed(() => transform.value.k >= maxZoom)
  /** While the user drags, pinches or turns the wheel, or a button's transition runs */
  const zooming = ref(false)

  const behavior = zoom<SVGSVGElement, unknown>()
    .scaleExtent([1, maxZoom])
    // The wheel only zooms with Ctrl, else it scrolls the page; other mouse buttons than the main one are left alone
    .filter((event: Event) => (event.type === 'wheel' ? (event as WheelEvent).ctrlKey : !(event as MouseEvent).button))
    .on('start', () => (zooming.value = true))
    .on('zoom', (event: D3ZoomEvent<SVGSVGElement, unknown>) => (transform.value = event.transform))
    .on('end', () => (zooming.value = false))

  function updateExtents(): void {
    const corners: [[number, number], [number, number]] = [[left, 0], [width.value - right, height]]
    behavior.extent(corners).translateExtent(corners)
  }

  /** The transform that shows the range from `from` with the zoom factor `k` */
  const startingAt = (from: number, k: number) => zoomIdentity.translate(left - k * baseX.value(from), 0).scale(k)

  watch(width, (_, previous) => {
    const { k, x: offset } = transform.value
    // The offset is in px of the old width; the range it meant is kept
    const from = (((left - offset) / k - left) / (previous - right - left)) * 100
    updateExtents()
    if (svg.value && k > 1) select(svg.value).call(behavior.transform, startingAt(from, k))
  })

  watch(svg, (element, previous) => {
    if (previous) select(previous).on('.zoom', null)
    if (element) {
      updateExtents()
      select(element).call(behavior).call(behavior.transform, transform.value)
    }
  })
  onBeforeUnmount(() => {
    if (svg.value) select(svg.value).on('.zoom', null)
  })

  const DURATION = 250

  /** Zooms around `at` (in percent), by default the middle of the shown range */
  function zoomBy(factor: number, at: number = (domain.value[0] + domain.value[1]) / 2): void {
    if (svg.value) select(svg.value).transition().duration(DURATION).call(behavior.scaleBy, factor, [x.value(at), height / 2])
  }
  /** Shows exactly this range (in percent) */
  function zoomTo(from: number, to: number): void {
    if (svg.value) select(svg.value).transition().duration(DURATION).call(behavior.transform, startingAt(from, 100 / (to - from)))
  }
  function resetZoom(): void {
    if (svg.value) select(svg.value).transition().duration(DURATION).call(behavior.transform, zoomIdentity)
  }
  /** Pans without zooming until `at` (in percent) is in the middle, as far as the ends of the axis allow */
  function panTo(at: number): void {
    if (svg.value) select(svg.value).call(behavior.translateTo, baseX.value(at), height / 2)
  }

  return { x, domain, zoomed, atMaximum, zooming, zoomBy, zoomTo, resetZoom, panTo }
}
