/** People drawn like those in the logo. Each stands on y = 0, and takes its colour from the group it is in. */
export const Person = () => <><circle cy={-61} r={11} /><path d="M-16 0 V-28 A16 16 0 0 1 16 -28 V0 Z" /></>;

/** cross: the colour of the cross on their chest, as a class. */
export const HealthWorker = ({ cross }: { cross: string }) => (
  <><Person /><path d="M0 -29 V-13 M-8 -21 H8" className={cross} strokeWidth={5} /></>
);

/** A grown-up, and a smaller one next to them. */
export const Carer = () => (
  <>
    <g transform="translate(-9 0)"><Person /></g>
    <g transform="translate(19 0) scale(0.62)"><Person /></g>
  </>
);

export const Team = () => (
  <>
    <g transform="translate(-20 0) scale(0.72)" opacity={0.6}><Person /></g>
    <g transform="translate(20 0) scale(0.72)" opacity={0.6}><Person /></g>
    <Person />
  </>
);
