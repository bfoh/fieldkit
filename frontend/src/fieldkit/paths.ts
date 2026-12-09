/** FieldKit's addresses, in one place like UNDM's paths.ts (D-120). */
export const fkPaths = {
  sweep: '/fieldkit/sweep',
  sweepRun: (id: string) => `/fieldkit/sweep/${id}`,
} as const;
