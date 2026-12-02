import { Fragment, useState } from 'react';
import { draftsApi } from '../api';
import type { DraftDetail, DraftStatus } from '../types';
import { useAsync } from '../hooks/useAsync';
import { formatDate, formatDayOfMonth, formatRelative, formatWeekday, formatWon } from '../utils/format';

/** 입고 예정일. 서버에 아직 없으면 생성일로 보여줌 */
const dateOf = (draft: { targetDate: string | null; createdAt: string }) => draft.targetDate ?? draft.createdAt.slice(0, 10);
/** 수량 표시. 서버에 없는 값은 "-" */
const qty = (value: number | null, unit: string) => (value === null ? '-' : `${value.toLocaleString()} ${unit}`);
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { DRAFT_STATUS_LABEL, DraftStatusBadge } from '../components/StatusBadge';
import { AsyncView, EmptyState } from '../components/StateView';

/** 발주 초안 상세. 행 누르면 AI 근거 펼쳐짐, '대기'일 때만 수정 가능 */
function DraftDetailView({ draftId, onBack, onChanged }: { draftId: number; onBack: () => void; onChanged: () => void }) {
  const draft = useAsync(() => draftsApi.get(draftId), [draftId]);
  const [edits, setEdits] = useState<Record<number, number>>({}); // 고친 수량 (승인할 때 저장)
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  // 승인: 고친 수량 먼저 저장하고 승인. 반려: 바로 반려
  const decide = async (current: DraftDetail, status: 'approved' | 'rejected') => {
    setSaving(true);
    setError('');
    try {
      if (status === 'approved') {
        for (const item of current.items) {
          const final = edits[item.id];
          if (final !== undefined && final !== item.final) await draftsApi.updateItem(current.id, item.id, final);
        }
      }
      draft.setData(await draftsApi.decide(current.id, status));
      setEdits({});
      onChanged();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '처리하지 못했어요.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="content draft-detail-page">
      <section className="draft-detail-heading">
        <button onClick={onBack}><Icon name="arrow" size={18} /> 목록으로</button>
      </section>
      <AsyncView state={draft}>
        {(current) => {
          const editable = current.status === 'pending';
          const finalOf = (itemId: number, saved: number) => edits[itemId] ?? saved;
          // 금액 = 최종 수량 ÷ 묶음 단위 × 묶음 단가 (서버 계산과 같음). 단가 있는 품목만 더하고, 하나도 없으면 "-"
          const amounts = current.items.flatMap((item) => (item.price === null ? [] : [Math.round((finalOf(item.id, item.final) / (item.packSize || 1)) * item.price)]));
          const total = amounts.length ? amounts.reduce((sum, amount) => sum + amount, 0) : null;
          const changedCount = current.items.filter((item) => finalOf(item.id, item.final) !== item.recommended).length;
          return <>
            <div className="draft-title-line">
              <div><h1>{formatDate(dateOf(current))} 발주 초안</h1><p>{current.targetDate ? `${formatWeekday(current.targetDate)} 입고 예정 · ` : ''}AI가 {formatRelative(current.createdAt)}에 생성했어요.</p></div>
              <DraftStatusBadge status={current.status} />
            </div>
            <div className="draft-ai-notice"><span><Icon name="sparkle" size={20} /></span><div><strong>예상 수요를 분석한 발주 초안이에요</strong><p>판매 추세, 요일, 날씨와 현재 재고를 함께 분석했습니다. 최종 수량을 확인하고 승인해주세요.</p></div></div>
            <section className="draft-detail-card">
              <div className="draft-table-heading"><div><h2>추천 품목</h2><span>총 {current.items.length}개 품목</span></div><p><i /> 행을 클릭하면 AI 예측 근거를 볼 수 있어요.</p></div>
              {current.items.length === 0 ? <EmptyState icon="draft" title="추천할 품목이 없어요" description="재고가 충분해서 이번엔 발주할 게 없어요." /> : (
                <table className="draft-detail-table">
                  <thead><tr><th>품목명</th><th className="right">현재고</th><th className="right">예측 수요</th><th className="right">추천 수량</th><th className="right">최종 수량</th><th>단위</th><th>거래처</th><th /></tr></thead>
                  <tbody>{current.items.map((item) => {
                    const final = finalOf(item.id, item.final);
                    const changed = final !== item.recommended;
                    const expanded = expandedId === item.id;
                    return (
                      <Fragment key={item.id}>
                        <tr className={`draft-item-row ${expanded ? 'expanded' : ''}`} onClick={() => setExpandedId(expanded ? null : item.id)}>
                          <td><div className="inventory-name"><span>{item.name.slice(0, 1)}</span><div><strong>{item.name}</strong><small>{item.detail}</small></div></div></td>
                          <td className="right">{qty(item.stock, item.unit)}</td>
                          <td className="right"><strong>{qty(item.demand, item.unit)}</strong></td>
                          <td className="right recommended-qty"><Icon name="sparkle" size={14} /> {item.recommended.toLocaleString()} {item.unit}</td>
                          {/* 수량 칸 누를 때 행 안 접히게 막음 */}
                          <td className="right" onClick={(event) => event.stopPropagation()}>
                            <div className={`final-qty-input ${changed ? 'changed' : ''}`}><input type="number" min="0" step="1" value={final} disabled={!editable || saving} onChange={(event) => setEdits((current) => ({ ...current, [item.id]: Number(event.target.value) }))} /><span>{item.unit}</span></div>
                            {changed && <small className="changed-label">추천값에서 변경됨</small>}
                          </td>
                          <td>{item.unit}</td><td>{item.supplier ? <span className="supplier-name"><i />{item.supplier}</span> : '-'}</td>
                          <td><button className="expand-button" aria-label="AI 예측 근거 보기"><Icon name="chevron" size={17} /></button></td>
                        </tr>
                        {expanded && <tr className="prediction-row"><td colSpan={8}>
                          <div className="prediction-panel">
                            <div className="prediction-panel-title"><span><Icon name="sparkle" size={17} /></span><div><strong>AI 예측 근거</strong>{item.demand !== null && <p>{item.name}의 예측 수요는 <b>{item.demand} {item.unit}</b>이에요.</p>}</div></div>
                            {item.reason && <p className="prediction-empty">{item.reason}</p>}
                            {item.factors.length === 0 ? !item.reason && <p className="prediction-empty">이 품목은 표시할 근거가 없어요.</p> : (
                              <div className="factor-list">{item.factors.map((factor) => (
                                <div key={factor.label} className={factor.value < 0 ? 'negative' : ''}>
                                  <div className="factor-label"><strong>{factor.label}</strong><span>{factor.value > 0 ? '+' : ''}{factor.value}%</span></div>
                                  {/* 막대 길이 = 영향% × 3.2 (최대 82%) */}
                                  <div className="factor-bar"><i style={{ width: `${Math.min(Math.abs(factor.value) * 3.2, 82)}%` }} /></div>
                                  <small>{factor.detail}</small>
                                </div>
                              ))}</div>
                            )}
                            {/* TODO: 실제 공식엔 안전재고, 입고예정도 들어감. 여기 표시랑 계산 안 맞아 보일 수 있음 */}
                            {item.stock !== null && item.demand !== null && <div className="prediction-formula"><span>현재고</span><b>{item.stock}</b><Icon name="arrow" size={14} /><span>예측 수요</span><b>{item.demand}</b><Icon name="arrow" size={14} /><span>추천 수량</span><strong>{item.recommended} {item.unit}</strong></div>}
                          </div>
                        </td></tr>}
                      </Fragment>
                    );
                  })}</tbody>
                </table>
              )}
            </section>
            <div className="draft-bottom-bar">
              {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
              <div className="draft-total-info"><span>총 예상 발주 금액<small>{changedCount > 0 ? `${changedCount}개 품목 수량 변경됨` : '모든 추천 수량을 확인해주세요'}</small></span><strong>{formatWon(total)} {total !== null && <small>원</small>}</strong></div>
              {editable
                ? <div className="draft-decision-buttons"><button disabled={saving} onClick={() => void decide(current, 'rejected')}>반려</button><button disabled={saving || current.items.length === 0} onClick={() => void decide(current, 'approved')}><Icon name="check" size={18} /> {saving ? '처리 중...' : '승인하고 발주하기'}</button></div>
                : <div className="decision-complete"><Icon name={current.status === 'approved' ? 'check' : 'alert'} size={19} /><span>이 초안은 <strong>{DRAFT_STATUS_LABEL[current.status]}</strong> 처리되었습니다.</span></div>}
            </div>
          </>;
        }}
      </AsyncView>
    </div>
  );
}

// 만료(expired)는 MVP에서 안 보여줌
const FILTERS = ['all', 'pending', 'approved', 'rejected'] as const;
type Filter = (typeof FILTERS)[number];

/** 발주 초안 목록. 카드 누르면 상세로 바뀜 */
export function DraftsPage({ onChanged }: { onChanged?: () => void }) {
  // 만료된 초안은 목록에서 뺌
  const drafts = useAsync(async () => (await draftsApi.list()).filter((draft) => draft.status !== 'expired'), []);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [filter, setFilter] = useState<Filter>('all');

  if (selectedId !== null) return <DraftDetailView draftId={selectedId} onBack={() => setSelectedId(null)} onChanged={() => { drafts.reload(); onChanged?.(); }} />;

  return (
    <div className="content drafts-page">
      <PageHeading title="발주 초안" description="AI가 매일 준비한 발주 수량을 확인하고 승인하세요." />
      <AsyncView state={drafts} isEmpty={(list) => list.length === 0}
        empty={<EmptyState icon="draft" title="아직 만들어진 발주 초안이 없어요" description="판매 데이터가 쌓이면 AI가 매일 새벽 초안을 만들어줘요." />}>
        {(list) => {
          const countOf = (status: DraftStatus) => list.filter((draft) => draft.status === status).length;
          const visible = filter === 'all' ? list : list.filter((draft) => draft.status === filter);
          return <>
            <section className="draft-list-summary">
              <div><span><Icon name="draft" size={22} /></span><p>확인할 초안<strong>{countOf('pending')}<small>건</small></strong></p></div>
              {/* TODO: 마감시간 거래처마다 다름 */}
              {countOf('pending') > 0 && <p><Icon name="sparkle" size={17} /> 오늘 발주 초안이 준비됐어요. <b>오후 2시 전</b>에 승인하면 내일 입고돼요.</p>}
            </section>
            <div className="draft-filter">{FILTERS.map((value) => (
              <button key={value} className={filter === value ? 'active' : ''} onClick={() => setFilter(value)}>
                {value === 'all' ? '전체' : DRAFT_STATUS_LABEL[value]}<span>{value === 'all' ? list.length : countOf(value)}</span>
              </button>
            ))}</div>
            <section className="draft-cards">
              {visible.length === 0 && <EmptyState icon="draft" title="해당 상태의 초안이 없어요" />}
              {visible.map((draft) => <article key={draft.id} className={`draft-card draft-${DRAFT_STATUS_LABEL[draft.status]}`}>
                <div className="draft-date"><span>{formatDayOfMonth(dateOf(draft))}</span><p><strong>{formatDate(dateOf(draft))}</strong><small>{draft.targetDate ? `${formatWeekday(draft.targetDate)} 입고 · ` : ''}{formatRelative(draft.createdAt)} 생성</small></p></div>
                <div className="draft-card-stat"><span>품목 수</span><strong>{draft.itemCount}<small>개</small></strong></div>
                <div className="draft-card-stat amount-stat"><span>예상 발주 금액</span><strong>{formatWon(draft.amount)}{draft.amount !== null && <small>원</small>}</strong></div>
                <DraftStatusBadge status={draft.status} />
                <button className="draft-open" onClick={() => setSelectedId(draft.id)}>{draft.status === 'pending' ? '확인하고 승인하기' : '상세 보기'}<Icon name="chevron" size={17} /></button>
              </article>)}
            </section>
          </>;
        }}
      </AsyncView>
    </div>
  );
}
