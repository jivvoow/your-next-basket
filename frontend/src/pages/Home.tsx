import { useCallback, useMemo, useState } from 'react';
import { CustomerPicker } from '../components/CustomerPicker';
import { DetailDrawer, type DrawerTarget } from '../components/DetailDrawer';
import { DiscoverySection } from '../components/home/DiscoverySection';
import { ExploreMore } from '../components/home/ExploreMore';
import { HomeHero } from '../components/home/HomeHero';
import { RepeatSection } from '../components/home/RepeatSection';
import { VerifiedGate } from '../components/VerifiedGate';
import type { AppData, ModelKey, RecItem, RepeatModel, Segment } from '../data/types';
import { customerLabel, MODEL_INFO, SEGMENTS } from '../lib/models';
import { useLiveRecs } from '../lib/useLiveRecs';

/** Gate: Home renders recommendations only from verified data (D-022/D-024). */
export default function Home() {
  return <VerifiedGate>{(data) => <HomeView data={data} />}</VerifiedGate>;
}

/** Page state lives here; each section is a component under components/home/. */
export function HomeView({ data, live }: { data: AppData; live?: Parameters<typeof useLiveRecs>[2] }) {
  const bySeg = useMemo(
    () => Object.fromEntries(SEGMENTS.map((s) => [s.key, data.customers.filter((c) => c.segment === s.key)])) as Record<Segment, AppData['customers']>,
    [data],
  );
  const firstSeg = SEGMENTS.find((s) => bySeg[s.key].length)!.key;
  const [segment, setSegment] = useState<Segment>(firstSeg);
  const [index, setIndex] = useState(0);
  const [model, setModel] = useState<RepeatModel>('M1');
  const [prevModel, setPrevModel] = useState<RepeatModel | null>(null);
  const [compare, setCompare] = useState(false);
  const [openTop, setOpenTop] = useState(false);
  const [openDisc, setOpenDisc] = useState(false);
  const [drawer, setDrawer] = useState<DrawerTarget | null>(null);

  const customer = bySeg[segment][index]!;
  const hits = useMemo(() => new Set(customer.next_basket.map((x) => x.product_id)), [customer]);
  // hero preview: the first three records of the list rendered below (same customer, same model)
  // D-018 A: M1 / M0 / M2 LIVE from the server when available (verified), otherwise the precomputed lists
  const { recs, status: liveStatus } = useLiveRecs(data, customer, live);
  const top3 = recs.repeat[model].slice(0, 3).map((r) => data.products.get(r.product_id)!);

  const switchModel = (m: RepeatModel) => {
    setPrevModel(model);
    setModel(m);
  };
  const n = bySeg[segment].length;
  const resetFor = (seg: Segment, i: number) => {
    setSegment(seg);
    setIndex(i);
    setPrevModel(null);
  };
  const open = (m: ModelKey) => (item: RecItem, el: HTMLElement) => setDrawer({ item, model: m, returnFocus: el });
  const closeDrawer = useCallback(() => setDrawer(null), []);

  return (
    <div className="wrap" data-live={liveStatus}>
      <HomeHero
        customerName={customerLabel(customer.demo_id)}
        segmentLabel={SEGMENTS.find((s) => s.key === segment)!.label}
        modelName={MODEL_INFO[model].name}
        personalized={model !== 'M0'}
        nOrders={customer.n_past_orders}
        top3={top3}
      />
      <CustomerPicker
        data={data}
        segment={segment}
        customer={customer}
        index={index}
        count={n}
        onSegment={(s) => resetFor(s, 0)}
        onPrev={() => resetFor(segment, (index - 1 + n) % n)}
        onNext={() => resetFor(segment, (index + 1) % n)}
      />
      <RepeatSection
        data={data}
        recs={recs}
        customer={customer}
        model={model}
        prevModel={prevModel}
        onModel={switchModel}
        compare={compare}
        onCompare={setCompare}
        hits={hits}
        open={openTop}
        onToggleOpen={() => setOpenTop((v) => !v)}
        onOpenItem={open(model)}
      />
      <DiscoverySection data={data} recs={recs} customer={customer} open={openDisc} onToggleOpen={() => setOpenDisc((v) => !v)} onOpenItem={open('M2_cosine')} />
      <ExploreMore />
      <DetailDrawer target={drawer} products={data.products} compare={compare} hits={hits} issues={drawer ? data.reasonIssues.get(drawer.item) : undefined} onClose={closeDrawer} />
    </div>
  );
}
