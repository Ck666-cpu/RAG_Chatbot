import { findPassage } from './document-viewer.component';

const DOC = `7. TERMINATION
7.1 Early termination by the Tenant: the Tenant may end the tenancy after the first
twelve (12) months by giving two (2) months' written notice.
7.2 Termination by the Landlord: the Landlord may terminate if rent is unpaid.`;

describe('findPassage (citation viewer)', () => {
  it('finds a passage even when line breaks and case differ', () => {
    const excerpt = "7.1 EARLY termination by the Tenant: the Tenant may end the tenancy after the first twelve (12) months";
    const p = findPassage(DOC, excerpt)!;
    expect(p).not.toBeNull();
    expect(p.match.startsWith('7.1 Early termination')).toBeTrue();
    expect(p.before).toBe('7. TERMINATION\n');
    expect(p.before + p.match + p.after).toBe(DOC);       // nothing lost or duplicated
  });

  it('falls back to the start of a long excerpt that was cut or edited later on', () => {
    const excerpt = "7.2 Termination by the Landlord: the Landlord may terminate if rent is unpaid for a very long time and more";
    const p = findPassage(DOC, excerpt)!;
    expect(p.match).toContain('7.2 Termination by the Landlord');
  });

  it('returns null when the passage is not in the document', () => {
    expect(findPassage(DOC, 'The monthly rent is RM3,500 payable in advance')).toBeNull();
  });

  it('ignores empty or tiny excerpts', () => {
    expect(findPassage(DOC, '')).toBeNull();
    expect(findPassage(DOC, '7.1')).toBeNull();
    expect(findPassage('', 'anything at all here')).toBeNull();
  });
});
