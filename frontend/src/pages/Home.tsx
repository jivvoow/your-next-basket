import { useCallback, useMemo, useState } from 'react';
import { CustomerPicker } from '../components/CustomerPicker';
import { DetailDrawer, type DrawerTarget } from '../components/DetailDrawer';
import { DiscoverySection } from '../components/home/DiscoverySection';
import { ExploreMore } from '../components/home/ExploreMore';
import { HomeHero } from '../components/home/HomeHero';
import { RepeatSection } from '../components/home/RepeatSection';
import { VerifiedGate } from '../components/VerifiedGate';
import type { AppData, ModelKey, RecItem, RepeatModel, Segment } from '../data/types';
import { SEGMENTS } from '../lib/models';

/** Gate: Home renders recommendations only from verified data (D-022/D-024). */
export default function Home() {
  return <VerifiedGate>{(data) => <HomeView data={data} />}</VerifiedGate>;
}

/** Page state lives here; each section is a component under components/home/. */
export function HomeView({ data }: { data: AppData }) {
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
  // hero still life: the most bought products overall (the same for every customer), not a customer's list
  const heroProducts = useMemo(() => data.recs[data.customers[0]!.demo_id]!.repeat.M0.slice(0, 3).map((r) => data.products.get(r.product_id)!), [data]);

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
    <div className="wrap">
      <HomeHero products={heroProducts} />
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
      <DiscoverySection data={data} customer={customer} open={openDisc} onToggleOpen={() => setOpenDisc((v) => !v)} onOpenItem={open('M2_cosine')} />
      <ExploreMore />
      <DetailDrawer target={drawer} products={data.products} compare={compare} hits={hits} issues={drawer ? data.reasonIssues.get(drawer.item) : undefined} onClose={closeDrawer} />
    </div>
  );
}
