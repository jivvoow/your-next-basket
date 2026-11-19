// Motion features (animations, gestures, layout) loaded as a separate chunk after the entry (LazyMotion in App.tsx).
// domMax: layout animations (rank re-ordering) are used, so the full feature set is needed.
export { domMax as default } from 'motion/react';
