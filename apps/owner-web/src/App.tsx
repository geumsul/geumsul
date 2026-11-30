/**
 * 오더핏 사장님용 웹 (Figma Make 시안)
 * 화면 8개 다 이 파일에 있음. 데이터는 전부 mock
 * TODO: 레포 옮길 때 화면별로 파일 쪼개고, react-router 붙이고, mock을 API로 바꾸기
 */
import { Fragment, useRef, useState, type ReactNode } from 'react';

/* ============================================================
 * 1. 공통 — 아이콘, 메뉴, 작은 UI 컴포넌트
 * ============================================================ */

type IconName =
  | 'home'
  | 'draft'
  | 'history'
  | 'inventory'
  | 'items'
  | 'upload'
  | 'settings'
  | 'bell'
  | 'chevron'
  | 'sparkle'
  | 'check'
  | 'alert'
  | 'arrow'
  | 'minus'
  | 'plus'
  | 'eye'
  | 'search'
  | 'close';

/** SVG 아이콘. 부모 글자색 따라감 */
function Icon({ name, size = 22 }: { name: IconName; size?: number }) {
  const paths: Record<IconName, ReactNode> = {
    home: <><path d="m3 10 9-7 9 7" /><path d="M5 9v11h14V9M9 20v-6h6v6" /></>,
    draft: <><path d="M6 3h9l4 4v14H6z" /><path d="M14 3v5h5M9 12h6M9 16h4" /></>,
    history: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></>,
    inventory: <><path d="m4 7 8-4 8 4-8 4zM4 7v10l8 4 8-4V7M12 11v10" /></>,
    items: <><path d="M4 4h16v16H4zM8 8h8M8 12h8M8 16h5" /></>,
    upload: <><path d="M12 16V4M7 9l5-5 5 5" /><path d="M5 14v6h14v-6" /></>,
    settings: <><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.6v-.2h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z" /></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" /></>,
    chevron: <path d="m9 18 6-6-6-6" />,
    sparkle: <><path d="m12 3 1.4 3.6L17 8l-3.6 1.4L12 13l-1.4-3.6L7 8l3.6-1.4z" /><path d="m18 14 .8 2.2L21 17l-2.2.8L18 20l-.8-2.2L15 17l2.2-.8z" /></>,
    check: <path d="m5 12 4 4L19 6" />,
    alert: <><path d="M12 4 3 20h18z" /><path d="M12 9v5M12 17h.01" /></>,
    arrow: <><path d="M5 12h14M14 7l5 5-5 5" /></>,
    minus: <path d="M5 12h14" />,
    plus: <path d="M12 5v14M5 12h14" />,
    eye: <><path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z" /><circle cx="12" cy="12" r="2.5" /></>,
    search: <><circle cx="11" cy="11" r="7" /><path d="m16 16 4 4" /></>,
    close: <path d="m6 6 12 12M18 6 6 18" />,
  };
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths[name]}
    </svg>
  );
}

/** 사이드바 메뉴. label로 화면 바꿈 */
const menuItems: { label: string; icon: IconName; count?: number }[] = [
  { label: '홈', icon: 'home' },
  // TODO: 배지 숫자 하드코딩임
  { label: '발주 초안', icon: 'draft', count: 1 },
  { label: '발주 내역', icon: 'history' },
  { label: '재고', icon: 'inventory' },
  { label: '품목 관리', icon: 'items' },
  { label: '판매 업로드', icon: 'upload' },
  { label: '매장 설정', icon: 'settings' },
];

/** 상태 배지. 여러 화면에서 같이 씀 */
function StatusBadge({ children, tone = 'success' }: { children: ReactNode; tone?: 'success' | 'warning' | 'neutral' }) {
  return <span className={`status-badge badge-${tone}`}>{children}</span>;
}

/* ============================================================
 * 2. 품목 관리
 * ============================================================ */

/** 품목. 백엔드 API 나오면 필드 맞추기 */
type ManagedItem = {
  id: number;
  name: string;
  category: string;
  unit: string;
  bundle: string;
                       // TODO: 묶음 단위 숫자(pack_size)로 받아야 함
  safetyStock: number;
  leadTime: number;
  supplier: string;
};

const managedItemSeed: ManagedItem[] = [
  { id: 1, name: '양파', category: '채소', unit: 'kg', bundle: '1망 = 10kg', safetyStock: 5, leadTime: 1, supplier: '신선유통' },
  { id: 2, name: '대파', category: '채소', unit: '단', bundle: '1박스 = 10단', safetyStock: 5, leadTime: 1, supplier: '신선유통' },
  { id: 3, name: '돼지고기 앞다리살', category: '육류', unit: 'kg', bundle: '1박스 = 10kg', safetyStock: 8, leadTime: 2, supplier: '우리축산' },
  { id: 4, name: '두부', category: '가공식품', unit: '개', bundle: '1박스 = 20개', safetyStock: 10, leadTime: 1, supplier: '한결식품' },
  { id: 5, name: '계란', category: '유제품·난류', unit: '판', bundle: '1박스 = 6판', safetyStock: 3, leadTime: 1, supplier: '바른계란' },
  { id: 6, name: '고춧가루', category: '양념·소스', unit: 'kg', bundle: '1봉 = 1kg', safetyStock: 2, leadTime: 3, supplier: '한결식품' },
  { id: 7, name: '쌀', category: '곡류', unit: '포대', bundle: '1포대 = 20kg', safetyStock: 2, leadTime: 2, supplier: '좋은쌀상회' },
  { id: 8, name: '참기름', category: '양념·소스', unit: '병', bundle: '1박스 = 12병', safetyStock: 4, leadTime: 2, supplier: '한결식품' },
];

/** 새 품목 추가 패널 (오른쪽에서 나옴) */
function ItemAddPanel({ onClose, onAdd }: { onClose: () => void; onAdd: (item: Omit<ManagedItem, 'id'>) => void }) {
  // TODO: 여기서 품목 추가 API 부르기
  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    onAdd({
      name: String(data.get('itemName')),
      category: String(data.get('category')),
      unit: String(data.get('unit')),
      bundle: String(data.get('bundle')),
      safetyStock: Number(data.get('safetyStock')),
      leadTime: Number(data.get('leadTime')),
      supplier: String(data.get('supplier')),
    });
  };

  return (
    <div className="panel-layer">
      <button className="panel-backdrop" aria-label="품목 추가 닫기" onClick={onClose} />
      <aside className="item-panel" aria-label="새 품목 추가">
        <div className="panel-header">
          <div><h2>새 품목 추가</h2><p>발주에 사용할 품목 정보를 입력해주세요.</p></div>
          <button aria-label="닫기" onClick={onClose}><Icon name="close" /></button>
        </div>
        <form onSubmit={submit}>
          <div className="panel-form-body">
            <label className="panel-field"><span>품목명 <em>필수</em></span><input name="itemName" placeholder="예: 감자" required autoFocus /></label>
            {/* TODO: 카테고리 필수인지 아직 안 정해짐. 선택으로 바뀌면 required 빼기 */}
            <label className="panel-field"><span>카테고리 <em>필수</em></span><select name="category" defaultValue="" required><option value="" disabled>카테고리를 선택해주세요</option><option>채소</option><option>육류</option><option>수산물</option><option>곡류</option><option>유제품·난류</option><option>가공식품</option><option>양념·소스</option><option>기타</option></select></label>
            <div className="panel-field-row">
              <label className="panel-field"><span>기본 단위 <em>필수</em></span><select name="unit" defaultValue="kg"><option>kg</option><option>개</option><option>박스</option><option>단</option><option>판</option><option>병</option><option>포대</option></select></label>
              <label className="panel-field"><span>안전재고 <em>필수</em></span><div className="input-unit"><input name="safetyStock" type="number" min="0" defaultValue="5" required /><small>기본 단위</small></div></label>
            </div>
            <label className="panel-field"><span>묶음 단위</span><input name="bundle" placeholder="예: 1박스 = 10kg" /><small>거래처에서 주문하는 포장 단위를 입력해주세요.</small></label>
            <label className="panel-field"><span>리드타임 <em>필수</em></span><div className="input-unit"><input name="leadTime" type="number" min="0" defaultValue="1" required /><small>일</small></div><small>주문 후 입고까지 걸리는 기간이에요.</small></label>
            <label className="panel-field"><span>거래처 <em>필수</em></span><select name="supplier" defaultValue="" required><option value="" disabled>거래처를 선택해주세요</option><option>신선유통</option><option>우리축산</option><option>한결식품</option><option>바른계란</option><option>좋은쌀상회</option></select></label>
            <div className="panel-tip"><Icon name="sparkle" size={18} /><p><strong>안전재고와 리드타임이 중요한 이유</strong><span>AI가 품절 없이 필요한 시점에 입고되도록 발주량과 날짜를 계산할 때 사용해요.</span></p></div>
          </div>
          <div className="panel-footer"><button type="button" onClick={onClose}>취소</button><button type="submit">품목 저장하기</button></div>
        </form>
      </aside>
    </div>
  );
}

function ItemsManagement() {
  const [items, setItems] = useState(managedItemSeed);
  const [search, setSearch] = useState('');
  const [panelOpen, setPanelOpen] = useState(false);
  const filteredItems = items.filter((item) => [item.name, item.category, item.supplier].some((value) => value.toLowerCase().includes(search.toLowerCase())));

  // 임시 id 붙여서 추가함. 실제론 서버가 줌
  const addItem = (item: Omit<ManagedItem, 'id'>) => {
    setItems((current) => [...current, { ...item, id: Math.max(...current.map((entry) => entry.id), 0) + 1 }]);
    setPanelOpen(false);
  };

  return (
    <div className="content item-management">
      <section className="page-heading">
        <div><p className="breadcrumb">홈 <Icon name="chevron" size={13} /> 품목 관리</p><h1>품목 관리</h1><p>발주할 품목과 거래 조건을 관리하세요.</p></div>
        <button className="add-item-button" onClick={() => setPanelOpen(true)}><Icon name="plus" size={18} /> 품목 추가</button>
      </section>
      <section className="item-list-card">
        <div className="item-toolbar">
          <div><h2>등록 품목</h2><span>총 {items.length}개</span></div>
          <label className="item-search"><Icon name="search" size={19} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="품목명, 카테고리, 거래처 검색" />{search && <button onClick={() => setSearch('')} aria-label="검색어 지우기"><Icon name="close" size={15} /></button>}</label>
        </div>
        <div className="items-table-wrap">
          <table className="items-table">
            <thead><tr><th>품목명</th><th>카테고리</th><th>단위</th><th>묶음 단위</th><th className="right">안전재고</th><th className="right">리드타임</th><th>거래처</th><th aria-label="관리" /></tr></thead>
            <tbody>
              {filteredItems.map((item) => (
                <tr key={item.id}>
                  <td><div className="managed-name"><span>{item.name.slice(0, 1)}</span><strong>{item.name}</strong></div></td>
                  <td><span className="category-badge">{item.category}</span></td>
                  <td><strong>{item.unit}</strong></td>
                  <td>{item.bundle || '-'}</td>
                  <td className="right"><strong>{item.safetyStock.toLocaleString()} {item.unit}</strong></td>
                  <td className="right">{item.leadTime}일</td>
                  <td><span className="supplier-name"><i />{item.supplier}</span></td>
                  {/* TODO: ••• 버튼 기능 없음. 수정/삭제 메뉴 만들기 */}
                  <td><button className="more-button" aria-label={`${item.name} 관리`}>•••</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {filteredItems.length === 0 && <div className="empty-items"><Icon name="search" size={28} /><strong>검색 결과가 없어요</strong><p>다른 검색어로 다시 찾아보세요.</p></div>}
        </div>
        {/* TODO: 페이지네이션 모양만 있음 */}
        <div className="item-list-footer"><span>전체 {items.length}개 중 {filteredItems.length}개 표시</span><div><button disabled><Icon name="chevron" size={15} /></button><button className="current">1</button><button disabled><Icon name="chevron" size={15} /></button></div></div>
      </section>
      {panelOpen && <ItemAddPanel onClose={() => setPanelOpen(false)} onAdd={addItem} />}
    </div>
  );
}

/* ============================================================
 * 3. 판매 업로드
 * ============================================================ */

const uploadHistory = [
  { date: '2025.05.22 23:42', file: 'sales_2025-05-22.csv', total: 248, success: 246, failed: 2, status: '일부 실패' },
  { date: '2025.05.21 23:38', file: 'sales_2025-05-21.csv', total: 231, success: 231, failed: 0, status: '완료' },
  { date: '2025.05.20 23:45', file: 'sales_2025-05-20.csv', total: 257, success: 257, failed: 0, status: '완료' },
  { date: '2025.05.19 23:41', file: 'sales_2025-05-19.csv', total: 219, success: 218, failed: 1, status: '일부 실패' },
];

function SalesUpload() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [fileName, setFileName] = useState('sales_2025-05-22.csv');
  const [hasResult, setHasResult] = useState(true);

  // TODO: 지금은 뭘 올려도 결과 고정임. 업로드 API 붙이기
  const processFile = (file?: File) => {
    if (!file) return;
    setFileName(file.name);
    setUploading(true);
    setHasResult(false);
    window.setTimeout(() => {
      setUploading(false);
      setHasResult(true);
    }, 550);
  };

  // CSV 양식 다운로드. BOM은 엑셀 한글 깨짐 방지용
  // TODO: 품목 단위인지 메뉴 단위인지 정해지면 양식 맞추기 (AI 쪽 샘플 따라가기)
  const downloadTemplate = () => {
    const csv ='\uFEFF판매일자,품목명,판매수량,단위,판매금액\n2025-05-23,김치찌개,12,개,108000\n';
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'OrderFit_판매데이터_양식.csv';
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="content sales-upload-page">
      <section className="page-heading">
        <div><p className="breadcrumb">홈 <Icon name="chevron" size={13} /> 판매 업로드</p><h1>판매 데이터 업로드</h1><p>판매 내역을 올리면 AI가 다음 발주량을 더 정확하게 예측해요.</p></div>
      </section>

      <section className="upload-card">
        <div className="upload-card-heading">
          <div><h2>CSV 파일 업로드</h2><p>하루 영업이 끝난 뒤 판매 데이터를 올려주세요.</p></div>
          <button onClick={downloadTemplate}><Icon name="upload" size={17} /> CSV 양식 다운로드</button>
        </div>
        <div
          className={`drop-zone ${dragging ? 'dragging' : ''} ${uploading ? 'uploading' : ''}`}
          onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => { event.preventDefault(); setDragging(false); processFile(event.dataTransfer.files[0]); }}
          onClick={() => inputRef.current?.click()}
        >
          <input ref={inputRef} type="file" accept=".csv,text/csv" onChange={(event) => processFile(event.target.files?.[0])} />
          <div className="drop-icon"><Icon name="upload" size={27} /></div>
          {uploading ? <><strong>파일을 확인하고 있어요...</strong><p>{fileName}</p><div className="upload-progress"><i /></div></> : <><strong>CSV 파일을 여기에 끌어다 놓으세요</strong><p>또는 클릭해서 내 컴퓨터에서 파일을 선택하세요.</p><button type="button">파일 선택하기</button><small>CSV 형식 · 최대 10MB</small></>}
        </div>
        <div className="upload-guide">
          <span><Icon name="check" size={15} /> 첫 행에는 항목명이 있어야 해요</span>
          <span><Icon name="check" size={15} /> 날짜는 YYYY-MM-DD 형식으로 입력해주세요</span>
          <span><Icon name="check" size={15} /> 품목명은 등록된 품목과 같아야 해요</span>
        </div>
      </section>

      {hasResult && (
        <section className="upload-result-card">
          <div className="result-heading">
            <div><span className="result-file-icon"><Icon name="items" size={22} /></span><div><h2>업로드 결과</h2><p>{fileName} · 방금 전</p></div></div>
            <StatusBadge tone="warning">일부 확인 필요</StatusBadge>
          </div>
          <div className="result-summary">
            <div><span className="summary-icon total-icon"><Icon name="items" size={20} /></span><p>전체 행<strong>248 <small>건</small></strong></p></div>
            <div><span className="summary-icon success-icon"><Icon name="check" size={20} /></span><p>성공<strong>246 <small>건</small></strong></p></div>
            <div><span className="summary-icon failure-icon"><Icon name="alert" size={20} /></span><p>실패<strong>2 <small>건</small></strong></p></div>
          </div>
          <div className="failure-box">
            <div className="failure-title"><div><Icon name="alert" size={17} /><strong>확인이 필요한 행</strong><span>2건</span></div><p>실패한 행을 수정한 뒤 다시 업로드해주세요.</p></div>
            <table className="failure-table">
              <thead><tr><th>행 번호</th><th>입력 내용</th><th>실패 사유</th></tr></thead>
              <tbody>
                <tr><td><strong>18행</strong></td><td>돼지 앞다리 · 5kg</td><td><span>등록되지 않은 품목명입니다</span><small>‘돼지고기 앞다리살’로 수정해주세요.</small></td></tr>
                <tr><td><strong>127행</strong></td><td>2025/05/22 · 계란 · 3판</td><td><span>날짜 형식이 올바르지 않습니다</span><small>‘2025-05-22’ 형식으로 수정해주세요.</small></td></tr>
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="upload-history-card">
        <div className="history-heading"><div><h2>최근 업로드 이력</h2><p>최근 30일간 업로드한 판매 데이터예요.</p></div><button>전체 이력 보기 <Icon name="chevron" size={15} /></button></div>
        <table className="history-table">
          <thead><tr><th>업로드 일시</th><th>파일명</th><th className="right">전체 행</th><th className="right">성공</th><th className="right">실패</th><th>처리 상태</th></tr></thead>
          <tbody>{uploadHistory.map((history) => <tr key={history.date}><td>{history.date}</td><td><span className="history-file"><Icon name="items" size={16} />{history.file}</span></td><td className="right">{history.total}건</td><td className="right success-number">{history.success}건</td><td className={`right ${history.failed ? 'failure-number' : ''}`}>{history.failed}건</td><td><StatusBadge tone={history.failed ? 'warning' : 'success'}>{history.status}</StatusBadge></td></tr>)}</tbody>
        </table>
      </section>
    </div>
  );
}

/* ============================================================
 * 4. 재고 현황
 * ============================================================ */

/** 재고. 안전재고보다 적으면 '부족' */
type InventoryItem = {
  id: number;
  name: string;
  detail: string;
  stock: number;
  unit: string;
  safetyStock: number;
  updatedAt: string;
};

const inventorySeed: InventoryItem[] = [
  { id: 1, name: '양파', detail: '국내산 · 중', stock: 7.5, unit: 'kg', safetyStock: 5, updatedAt: '오늘 09:12' },
  { id: 2, name: '대파', detail: '국내산 · 1단', stock: 2, unit: '단', safetyStock: 5, updatedAt: '오늘 09:10' },
  { id: 3, name: '돼지고기 앞다리살', detail: '냉장 · 국내산', stock: 12.5, unit: 'kg', safetyStock: 8, updatedAt: '오늘 08:55' },
  { id: 4, name: '두부', detail: '찌개용 · 300g', stock: 8, unit: '개', safetyStock: 10, updatedAt: '어제 22:30' },
  { id: 5, name: '계란', detail: '대란 · 30구', stock: 1, unit: '판', safetyStock: 3, updatedAt: '어제 22:28' },
  { id: 6, name: '고춧가루', detail: '국내산 · 보통맛', stock: 3.2, unit: 'kg', safetyStock: 2, updatedAt: '어제 18:10' },
  { id: 7, name: '쌀', detail: '신동진 · 20kg', stock: 4, unit: '포대', safetyStock: 2, updatedAt: '5월 21일' },
  { id: 8, name: '참기름', detail: '국산 · 350ml', stock: 6, unit: '병', safetyStock: 4, updatedAt: '5월 21일' },
];

/** 재고 모달. adjust는 수량 덮어쓰기, dispose는 폐기 수량만큼 빼기 */
function InventoryModal({ item, mode, onClose, onSave }: { item: InventoryItem; mode: 'adjust' | 'dispose'; onClose: () => void; onSave: (quantity: number, memo: string) => void }) {
  const [quantity, setQuantity] = useState(mode === 'adjust' ? String(item.stock) : '');
  const [memo, setMemo] = useState('');
  const isDisposal = mode === 'dispose';

  return (
    <div className="inventory-modal-layer" role="presentation">
      <button className="inventory-modal-backdrop" aria-label="모달 닫기" onClick={onClose} />
      <section className="inventory-modal" role="dialog" aria-modal="true" aria-labelledby="inventory-modal-title">
        <div className="inventory-modal-header">
          <div className={isDisposal ? 'modal-icon danger' : 'modal-icon'}><Icon name={isDisposal ? 'alert' : 'inventory'} size={22} /></div>
          <div><h2 id="inventory-modal-title">{isDisposal ? '재고 폐기' : '실사 수량 조정'}</h2><p>{isDisposal ? '폐기할 수량과 사유를 기록해주세요.' : '실제로 확인한 재고 수량을 입력해주세요.'}</p></div>
          <button aria-label="닫기" onClick={onClose}><Icon name="close" size={20} /></button>
        </div>
        <div className="modal-item-summary">
          <span>{item.name.slice(0, 1)}</span>
          <div><strong>{item.name}</strong><small>{item.detail}</small></div>
          <p>현재고<strong>{item.stock.toLocaleString()} {item.unit}</strong></p>
        </div>
        <form onSubmit={(event) => { event.preventDefault(); onSave(Number(quantity), memo); }}>
          <label className="modal-field">
            <span>{isDisposal ? '폐기 수량' : '실제 재고 수량'} <em>필수</em></span>
            <div className="modal-quantity"><input type="number" min="0" max={isDisposal ? item.stock : undefined} step="0.1" value={quantity} onChange={(event) => setQuantity(event.target.value)} autoFocus required /><b>{item.unit}</b></div>
            {isDisposal && <small>현재고보다 많은 수량은 폐기할 수 없어요.</small>}
          </label>
          <label className="modal-field">
            <span>{isDisposal ? '폐기 사유 및 메모' : '조정 메모'} <em>{isDisposal ? '필수' : '선택'}</em></span>
            <textarea value={memo} onChange={(event) => setMemo(event.target.value)} placeholder={isDisposal ? '예: 유통기한 경과로 폐기' : '예: 월말 정기 재고 실사'} required={isDisposal} maxLength={100} />
            <small className="memo-count">{memo.length} / 100자</small>
          </label>
          {quantity && (
            <div className={`stock-preview ${isDisposal ? 'dispose-preview' : ''}`}>
              <span>조정 후 예상 재고</span>
              <strong>{(isDisposal ? Math.max(0, item.stock - Number(quantity)) : Number(quantity)).toLocaleString()} {item.unit}</strong>
            </div>
          )}
          <div className="inventory-modal-actions"><button type="button" onClick={onClose}>취소</button><button className={isDisposal ? 'dispose-submit' : ''} type="submit">{isDisposal ? '폐기 처리하기' : '수량 조정하기'}</button></div>
        </form>
      </section>
    </div>
  );
}

function InventoryStatus() {
  const [items, setItems] = useState(inventorySeed);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<'all' | 'low'>('all');
  const [modal, setModal] = useState<{ item: InventoryItem; mode: 'adjust' | 'dispose' } | null>(null);
  const lowCount = items.filter((item) => item.stock < item.safetyStock).length;
  const filteredItems = items.filter((item) => item.name.includes(search) && (filter === 'all' || item.stock < item.safetyStock));

  // TODO: 조정/폐기 API 붙이기 (메모도 같이)
  const saveChange = (quantity: number, memo: string) => {
    if (!modal) return;
    setItems((current) => current.map((item) => item.id === modal.item.id ? {
      ...item,
      stock: modal.mode === 'dispose' ? Math.max(0, item.stock - quantity) : quantity,
      updatedAt: '방금 전',
    } : item));
    void memo;
    setModal(null);
  };

  return (
    <div className="content inventory-page">
      <section className="page-heading">
        <div><p className="breadcrumb">홈 <Icon name="chevron" size={13} /> 재고</p><h1>재고 현황</h1><p>품목별 현재 재고와 안전재고 상태를 확인하세요.</p></div>
        <div className="inventory-updated"><Icon name="check" size={15} /> 마지막 업데이트: 오늘 오전 9:12</div>
      </section>
      <section className="inventory-summary">
        <button className={filter === 'all' ? 'selected' : ''} onClick={() => setFilter('all')}><span className="inventory-summary-icon"><Icon name="inventory" size={21} /></span><p>전체 품목<strong>{items.length}<small>개</small></strong></p></button>
        <button className={`low-summary ${filter === 'low' ? 'selected' : ''}`} onClick={() => setFilter('low')}><span className="inventory-summary-icon"><Icon name="alert" size={21} /></span><p>재고 부족<strong>{lowCount}<small>개</small></strong></p><em>확인 필요</em></button>
      </section>
      <section className="inventory-card">
        <div className="inventory-toolbar">
          <div><h2>품목별 재고</h2><span>안전재고 미만 품목은 빨간색으로 표시돼요.</span></div>
          <label className="item-search"><Icon name="search" size={19} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="품목명 검색" />{search && <button onClick={() => setSearch('')}><Icon name="close" size={15} /></button>}</label>
        </div>
        <table className="inventory-table">
          <thead><tr><th>품목명</th><th className="right">현재고</th><th>단위</th><th className="right">안전재고</th><th>상태</th><th>최근 변경</th><th>재고 관리</th></tr></thead>
          <tbody>{filteredItems.map((item) => {
            const isLow = item.stock < item.safetyStock;
            return <tr key={item.id} className={isLow ? 'low-row' : ''}>
              <td><div className="inventory-name"><span className={isLow ? 'low' : ''}>{item.name.slice(0, 1)}</span><div><strong>{item.name}</strong><small>{item.detail}</small></div></div></td>
              <td className={`right current-stock ${isLow ? 'low' : ''}`}><strong>{item.stock.toLocaleString()}</strong></td>
              <td>{item.unit}</td>
              <td className="right">{item.safetyStock.toLocaleString()} {item.unit}</td>
              <td><StatusBadge tone={isLow ? 'warning' : 'success'}>{isLow ? '부족' : '정상'}</StatusBadge></td>
              <td className="updated-cell">{item.updatedAt}</td>
              <td><div className="inventory-actions"><button onClick={() => setModal({ item, mode: 'adjust' })}>실사 조정</button><button onClick={() => setModal({ item, mode: 'dispose' })}>폐기</button></div></td>
            </tr>;
          })}</tbody>
        </table>
        {filteredItems.length === 0 && <div className="empty-items"><Icon name="inventory" size={28} /><strong>표시할 품목이 없어요</strong><p>검색어나 필터를 다시 확인해주세요.</p></div>}
        <div className="inventory-footer"><span>총 {filteredItems.length}개 품목</span><p><i /> 정상 {items.length - lowCount}개 <i /> 부족 {lowCount}개</p></div>
      </section>
      {modal && <InventoryModal item={modal.item} mode={modal.mode} onClose={() => setModal(null)} onSave={saveChange} />}
    </div>
  );
}

/* ============================================================
 * 5. 발주 초안 (가장 중요한 화면)
 * ============================================================ */

/** 초안 상태. 백엔드는 영어로 줄 듯 */
type DraftStatus = '대기' | '승인' | '반려' | '만료';
type DraftSummary = { id: number; date: string; day: string; createdAt: string; itemCount: number; amount: number; status: DraftStatus };

const draftSeed: DraftSummary[] = [
  { id: 1, date: '2025년 5월 23일', day: '금요일', createdAt: '오늘 오전 6:00 생성', itemCount: 8, amount: 287400, status: '대기' },
  { id: 2, date: '2025년 5월 22일', day: '목요일', createdAt: '어제 오전 6:00 생성', itemCount: 7, amount: 241800, status: '승인' },
  { id: 3, date: '2025년 5월 21일', day: '수요일', createdAt: '5월 21일 오전 6:00 생성', itemCount: 9, amount: 318200, status: '승인' },
  { id: 4, date: '2025년 5월 20일', day: '화요일', createdAt: '5월 20일 오전 6:00 생성', itemCount: 6, amount: 196500, status: '반려' },
  { id: 5, date: '2025년 5월 19일', day: '월요일', createdAt: '5월 19일 오전 6:00 생성', itemCount: 8, amount: 264900, status: '만료' },
];

type DraftItem = {
  id: number;
  name: string;
  detail: string;
  stock: number;
  demand: number;
  recommended: number;
  final: number; // 사장님이 고친 최종 수량
  unit: string;
  supplier: string;
  price: number;
  // AI 근거. AI 쪽 JSON 구조 나오면 맞추기
  factors: { label: string; value: number; detail: string }[];
};

// TODO: 목록 카드(8개·287,400원)랑 상세 합계(6개·339,500원) 안 맞음. 시연 전에 맞추기
const draftItemSeed: DraftItem[] = [
  { id: 1, name: '양파', detail: '국내산 · 중', stock: 3.2, demand: 11.8, recommended: 10, final: 10, unit: 'kg', supplier: '신선유통', price: 2800, factors: [{ label: '금요일 매출 효과', value: 15, detail: '평소 금요일 사용량이 높아요' }, { label: '비 예보 영향', value: -8, detail: '방문 고객이 다소 줄 수 있어요' }, { label: '최근 7일 사용 추세', value: 5, detail: '평균보다 사용량이 늘었어요' }] },
  { id: 2, name: '대파', detail: '국내산 · 1단', stock: 2, demand: 7.4, recommended: 6, final: 6, unit: '단', supplier: '신선유통', price: 3200, factors: [{ label: '안전재고 보충', value: 22, detail: '현재 재고가 안전재고보다 적어요' }, { label: '금요일 매출 효과', value: 12, detail: '금요일 평균 판매량을 반영했어요' }, { label: '최근 7일 사용 추세', value: 3, detail: '완만하게 사용량이 늘고 있어요' }] },
  // TODO: '단체 예약'은 우리 데이터에 없음. 빼기
  { id: 3, name: '돼지고기 앞다리살', detail: '냉장 · 국내산', stock: 4.5, demand: 18.2, recommended: 15, final: 15, unit: 'kg', supplier: '우리축산', price: 8900, factors: [{ label: '금요일 매출 효과', value: 18, detail: '제육볶음 주문이 금요일에 많아요' }, { label: '단체 예약 반영', value: 12, detail: '내일 12인 예약이 있어요' }, { label: '날씨 영향', value: -4, detail: '비 예보를 소폭 반영했어요' }] },
  { id: 4, name: '두부', detail: '찌개용 · 300g', stock: 8, demand: 25, recommended: 20, final: 20, unit: '개', supplier: '한결식품', price: 1100, factors: [{ label: '최근 7일 평균 대비', value: 5, detail: '찌개류 주문이 증가했어요' }, { label: '금요일 매출 효과', value: 11, detail: '금요일 평균 판매량을 반영했어요' }, { label: '현재 재고 반영', value: -6, detail: '남은 재고 8개를 차감했어요' }] },
  { id: 5, name: '계란', detail: '대란 · 30구', stock: 1, demand: 5.2, recommended: 4, final: 4, unit: '판', supplier: '바른계란', price: 7200, factors: [{ label: '안전재고 보충', value: 20, detail: '현재 재고가 1판뿐이에요' }, { label: '최근 7일 평균 대비', value: 7, detail: '계란 메뉴 판매가 늘었어요' }, { label: '날씨 영향', value: -3, detail: '날씨 영향을 소폭 반영했어요' }] },
  { id: 6, name: '쌀', detail: '신동진 · 20kg', stock: 2, demand: 2.8, recommended: 2, final: 2, unit: '포대', supplier: '좋은쌀상회', price: 54000, factors: [{ label: '금요일 매출 효과', value: 14, detail: '금요일 식사 주문량이 높아요' }, { label: '최근 7일 평균 대비', value: 2, detail: '평균과 비슷한 수준이에요' }] },
];

/** 초안 상태 배지 */
function DraftStatusBadge({ status }: { status: DraftStatus }) {
  return <span className={`draft-status status-${status}`}>{status}</span>;
}

/** 발주 초안 상세. 행 누르면 AI 근거 펼쳐짐, '대기'일 때만 수정 가능 */
function DraftDetail({ draft, onBack, onStatusChange }: { draft: DraftSummary; onBack: () => void; onStatusChange: (status: DraftStatus) => void }) {
  const [items, setItems] = useState(draftItemSeed);
  const [expandedId, setExpandedId] = useState<number | null>(1);
  const [status, setStatus] = useState(draft.status);
  const total = items.reduce((sum, item) => sum + item.final * item.price, 0);
  const changedCount = items.filter((item) => item.final !== item.recommended).length;
  const editable = status === '대기';

  // TODO: 승인/반려 API 붙이기 (수량 바꿨으면 그것도 같이)
  const finish = (nextStatus: DraftStatus) => {
    setStatus(nextStatus);
    onStatusChange(nextStatus);
  };

  return (
    <div className="content draft-detail-page">
      <section className="draft-detail-heading">
        <button onClick={onBack}><Icon name="arrow" size={18} /> 목록으로</button>
        <div className="draft-title-line"><div><h1>{draft.date} 발주 초안</h1><p>{draft.day} 입고 예정 · AI가 오늘 오전 6:00에 생성했어요.</p></div><DraftStatusBadge status={status} /></div>
      </section>
      {/* TODO: 신뢰도 92%는 AI가 안 주는 값임. AI 쪽에 물어보기 */}
      <div className="draft-ai-notice"><span><Icon name="sparkle" size={20} /></span><div><strong>내일 예상 수요를 분석한 발주 초안이에요</strong><p>판매 추세, 요일, 날씨와 현재 재고를 함께 분석했습니다. 최종 수량을 확인하고 승인해주세요.</p></div><small>예측 신뢰도 <b>92%</b></small></div>
      <section className="draft-detail-card">
        <div className="draft-table-heading"><div><h2>추천 품목</h2><span>총 {items.length}개 품목</span></div><p><i /> 행을 클릭하면 AI 예측 근거를 볼 수 있어요.</p></div>
        <table className="draft-detail-table">
          <thead><tr><th>품목명</th><th className="right">현재고</th><th className="right">예측 수요</th><th className="right">추천 수량</th><th className="right">최종 수량</th><th>단위</th><th>거래처</th><th /></tr></thead>
          <tbody>{items.map((item) => {
            const changed = item.final !== item.recommended;
            const expanded = expandedId === item.id;
            return (
              <Fragment key={item.id}>
                <tr key={item.id} className={`draft-item-row ${expanded ? 'expanded' : ''}`} onClick={() => setExpandedId(expanded ? null : item.id)}>
                  <td><div className="inventory-name"><span>{item.name.slice(0, 1)}</span><div><strong>{item.name}</strong><small>{item.detail}</small></div></div></td>
                  <td className="right">{item.stock.toLocaleString()} {item.unit}</td>
                  <td className="right"><strong>{item.demand.toLocaleString()} {item.unit}</strong></td>
                  <td className="right recommended-qty"><Icon name="sparkle" size={14} /> {item.recommended.toLocaleString()} {item.unit}</td>
                  {/* 수량 칸 누를 때 행 안 접히게 막음 */}
                  <td className="right" onClick={(event) => event.stopPropagation()}>
                    <div className={`final-qty-input ${changed ? 'changed' : ''}`}><input type="number" min="0" step="1" value={item.final} disabled={!editable} onChange={(event) => setItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, final: Number(event.target.value) } : entry))} /><span>{item.unit}</span></div>
                    {changed && <small className="changed-label">추천값에서 변경됨</small>}
                  </td>
                  <td>{item.unit}</td><td><span className="supplier-name"><i />{item.supplier}</span></td>
                  <td><button className="expand-button" aria-label="AI 예측 근거 보기"><Icon name="chevron" size={17} /></button></td>
                </tr>
                {expanded && <tr key={`${item.id}-reason`} className="prediction-row"><td colSpan={8}>
                  <div className="prediction-panel">
                    <div className="prediction-panel-title"><span><Icon name="sparkle" size={17} /></span><div><strong>AI 예측 근거</strong><p>{item.name}의 내일 예측 수요는 <b>{item.demand} {item.unit}</b>이에요.</p></div></div>
                    <div className="factor-list">{item.factors.map((factor) => (
                      <div key={factor.label} className={factor.value < 0 ? 'negative' : ''}>
                        <div className="factor-label"><strong>{factor.label}</strong><span>{factor.value > 0 ? '+' : ''}{factor.value}%</span></div>
                        {/* 막대 길이 = 영향% × 3.2 (최대 82%) */}
                        <div className="factor-bar"><i style={{ width: `${Math.min(Math.abs(factor.value) * 3.2, 82)}%` }} /></div>
                        <small>{factor.detail}</small>
                      </div>
                    ))}</div>
                    {/* TODO: 실제 공식엔 안전재고, 입고예정도 들어감. 여기 표시랑 계산 안 맞아 보일 수 있음 */}
                    <div className="prediction-formula"><span>현재고</span><b>{item.stock}</b><Icon name="arrow" size={14} /><span>예측 수요</span><b>{item.demand}</b><Icon name="arrow" size={14} /><span>추천 수량</span><strong>{item.recommended} {item.unit}</strong></div>
                  </div>
                </td></tr>}
              </Fragment>
            );
          })}</tbody>
        </table>
      </section>
      <div className="draft-bottom-bar">
        <div className="draft-total-info"><span>총 예상 발주 금액<small>{changedCount > 0 ? `${changedCount}개 품목 수량 변경됨` : '모든 추천 수량을 확인해주세요'}</small></span><strong>{total.toLocaleString()} <small>원</small></strong></div>
        {status === '대기' ? <div className="draft-decision-buttons"><button onClick={() => finish('반려')}>반려</button><button onClick={() => finish('승인')}><Icon name="check" size={18} /> 승인하고 발주하기</button></div> : <div className="decision-complete"><Icon name={status === '승인' ? 'check' : 'alert'} size={19} /><span>이 초안은 <strong>{status}</strong> 처리되었습니다.</span></div>}
      </div>
    </div>
  );
}

/** 발주 초안 목록. 카드 누르면 상세로 바뀜 */
function DraftsScreen() {
  const [drafts, setDrafts] = useState(draftSeed);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [filter, setFilter] = useState<'전체' | DraftStatus>('전체');
  const selected = drafts.find((draft) => draft.id === selectedId);

  if (selected) return <DraftDetail draft={selected} onBack={() => setSelectedId(null)} onStatusChange={(status) => setDrafts((current) => current.map((draft) => draft.id === selected.id ? { ...draft, status } : draft))} />;

  const visible = filter === '전체' ? drafts : drafts.filter((draft) => draft.status === filter);
  return (
    <div className="content drafts-page">
      <section className="page-heading">
        <div><p className="breadcrumb">홈 <Icon name="chevron" size={13} /> 발주 초안</p><h1>발주 초안</h1><p>AI가 매일 준비한 발주 수량을 확인하고 승인하세요.</p></div>
      </section>
      <section className="draft-list-summary">
        <div><span><Icon name="draft" size={22} /></span><p>확인할 초안<strong>{drafts.filter((draft) => draft.status === '대기').length}<small>건</small></strong></p></div>
        {/* TODO: 마감시간 거래처마다 다름 */}
        <p><Icon name="sparkle" size={17} /> 오늘 발주 초안이 준비됐어요. <b>오후 2시 전</b>에 승인하면 내일 입고돼요.</p>
      </section>
      <div className="draft-filter">{(['전체', '대기', '승인', '반려', '만료'] as const).map((value) => <button key={value} className={filter === value ? 'active' : ''} onClick={() => setFilter(value)}>{value}<span>{value === '전체' ? drafts.length : drafts.filter((draft) => draft.status === value).length}</span></button>)}</div>
      <section className="draft-cards">
        {visible.map((draft) => <article key={draft.id} className={`draft-card draft-${draft.status}`}>
          {/* 날짜에서 '일'만 잘라 씀. API 붙이면 바꾸기 */}
          <div className="draft-date"><span>{draft.date.slice(-3, -1)}</span><p><strong>{draft.date}</strong><small>{draft.day} · {draft.createdAt}</small></p></div>
          <div className="draft-card-stat"><span>품목 수</span><strong>{draft.itemCount}<small>개</small></strong></div>
          <div className="draft-card-stat amount-stat"><span>예상 발주 금액</span><strong>{draft.amount.toLocaleString()}<small>원</small></strong></div>
          <DraftStatusBadge status={draft.status} />
          <button className="draft-open" onClick={() => setSelectedId(draft.id)}>{draft.status === '대기' ? '확인하고 승인하기' : '상세 보기'}<Icon name="chevron" size={17} /></button>
        </article>)}
      </section>
    </div>
  );
}

/* ============================================================
 * 6. 발주 내역 · 입고
 * ============================================================ */

/** 발주 상태. 초안 승인하면 거래처별로 나눠서 생김 */
type OrderHistoryStatus = '발주됨' | '부분 입고' | '입고 완료';
type OrderHistory = {
  id: number;
  date: string;
  time: string;
  supplier: string;
  itemCount: number;
  amount: number;
  status: OrderHistoryStatus;
  expectedDate: string;
};

const orderHistorySeed: OrderHistory[] = [
  { id: 101, date: '2025년 5월 23일', time: '오늘 오전 9:24', supplier: '신선유통', itemCount: 3, amount: 68400, status: '발주됨', expectedDate: '5월 24일 오전' },
  { id: 102, date: '2025년 5월 23일', time: '오늘 오전 9:24', supplier: '우리축산', itemCount: 2, amount: 142500, status: '부분 입고', expectedDate: '5월 24일 오전' },
  { id: 103, date: '2025년 5월 23일', time: '오늘 오전 9:24', supplier: '한결식품', itemCount: 4, amount: 76500, status: '발주됨', expectedDate: '5월 24일 오후' },
  { id: 104, date: '2025년 5월 22일', time: '어제 오전 10:12', supplier: '신선유통', itemCount: 3, amount: 72100, status: '입고 완료', expectedDate: '5월 23일 오전' },
  { id: 105, date: '2025년 5월 22일', time: '어제 오전 10:12', supplier: '바른계란', itemCount: 2, amount: 39800, status: '입고 완료', expectedDate: '5월 23일 오전' },
  { id: 106, date: '2025년 5월 21일', time: '5월 21일 오전 9:50', supplier: '좋은쌀상회', itemCount: 2, amount: 118000, status: '입고 완료', expectedDate: '5월 22일 오전' },
];

/** 입고 품목. 발주 수량 − 누적 입고 = 미입고 */
type ReceiptItem = { id: number; name: string; detail: string; ordered: number; received: number; unit: string; price: number };

const receiptItemsByOrder: Record<number, ReceiptItem[]> = {
  101: [
    { id: 1, name: '양파', detail: '국내산 · 중', ordered: 10, received: 0, unit: 'kg', price: 2800 },
    { id: 2, name: '대파', detail: '국내산 · 1단', ordered: 6, received: 0, unit: '단', price: 3200 },
    { id: 3, name: '감자', detail: '국내산 · 중', ordered: 8, received: 0, unit: 'kg', price: 2650 },
  ],
  102: [
    { id: 4, name: '돼지고기 앞다리살', detail: '냉장 · 국내산', ordered: 15, received: 10, unit: 'kg', price: 8900 },
    { id: 5, name: '소고기 양지', detail: '냉장 · 국내산', ordered: 2, received: 2, unit: 'kg', price: 22500 },
  ],
  103: [
    { id: 6, name: '두부', detail: '찌개용 · 300g', ordered: 20, received: 0, unit: '개', price: 1100 },
    { id: 7, name: '고춧가루', detail: '국내산 · 보통맛', ordered: 3, received: 0, unit: 'kg', price: 14500 },
    { id: 8, name: '참기름', detail: '국산 · 350ml', ordered: 4, received: 0, unit: '병', price: 7500 },
    { id: 9, name: '된장', detail: '재래식 · 3kg', ordered: 2, received: 0, unit: '통', price: 9500 },
  ],
};

function OrderStatusBadge({ status }: { status: OrderHistoryStatus }) {
  return <span className={`order-status order-${status.replace(' ', '-')}`}><i />{status}</span>;
}

/** 발주 상세 + 입고 처리. 부분 입고 됨 */
function OrderHistoryDetail({ order, onBack, onStatusChange }: { order: OrderHistory; onBack: () => void; onStatusChange: (status: OrderHistoryStatus) => void }) {
  // mock에 없는 발주 열었을 때 쓰는 임시 품목
  const fallbackItems: ReceiptItem[] = Array.from({ length: order.itemCount }, (_, index) => ({ id: index + 50, name: ['양파', '대파', '두부', '계란'][index] || '식자재', detail: '등록 품목', ordered: 5 + index * 2, received: order.status === '입고 완료' ? 5 + index * 2 : 0, unit: index % 2 ? '개' : 'kg', price: 5000 }));
  const [items, setItems] = useState(() => (receiptItemsByOrder[order.id] || fallbackItems).map((item) => ({ ...item })));
  const [incoming, setIncoming] = useState<Record<number, number>>({});
  const [memo, setMemo] = useState('');
  const [receivedNotice, setReceivedNotice] = useState('');
  const status: OrderHistoryStatus = items.every((item) => item.received >= item.ordered) ? '입고 완료' : items.some((item) => item.received > 0) ? '부분 입고' : '발주됨';
  // TODO: 단위 다른 걸 그냥 더하고 있음. "품목 N개"로 바꾸기
  const inputTotal = Object.values(incoming).reduce((sum, value) => sum + (value || 0), 0);

  // TODO: 입고 API 붙이기
  const receive = () => {
    if (inputTotal <= 0) return;
    const next = items.map((item) => ({ ...item, received: Math.min(item.ordered, item.received + (incoming[item.id] || 0)) }));
    setItems(next);
    setIncoming({});
    const nextStatus: OrderHistoryStatus = next.every((item) => item.received >= item.ordered) ? '입고 완료' : '부분 입고';
    onStatusChange(nextStatus);
    setReceivedNotice(`${inputTotal.toLocaleString()}개 단위의 입고 처리가 완료됐어요.`);
    setMemo('');
  };

  return (
    <div className="content order-history-detail">
      <section className="draft-detail-heading">
        <button onClick={onBack}><Icon name="arrow" size={18} /> 발주 내역으로</button>
        <div className="order-detail-title"><div><h1>{order.supplier} 발주 상세</h1><p>발주번호 OF-{order.id} · {order.date} {order.time.replace(/^(오늘|어제) /, '')}</p></div><OrderStatusBadge status={status} /></div>
      </section>
      {receivedNotice && <div className="receipt-success"><Icon name="check" size={18} /><span>{receivedNotice}</span><button onClick={() => setReceivedNotice('')}><Icon name="close" size={15} /></button></div>}
      <section className="order-info-strip">
        <div><span>거래처</span><strong>{order.supplier}</strong></div><div><span>입고 예정일</span><strong>{order.expectedDate}</strong></div><div><span>발주 품목</span><strong>{order.itemCount}개</strong></div><div><span>총 발주 금액</span><strong>{order.amount.toLocaleString()}원</strong></div>
      </section>
      <section className="receipt-card">
        <div className="receipt-card-heading"><div><h2>품목별 입고 처리</h2><p>실제로 받은 수량을 입력해주세요. 일부 품목만 먼저 입고 처리할 수 있어요.</p></div><div className="receipt-legend"><span><i /> 입고 완료</span><span><i /> 미입고 수량</span></div></div>
        <table className="receipt-table">
          <thead><tr><th>품목명</th><th className="right">발주 수량</th><th className="right">누적 입고</th><th className="right">미입고</th><th>입고 상태</th><th className="right">이번 입고 수량</th></tr></thead>
          <tbody>{items.map((item) => {
            const remaining = Math.max(0, item.ordered - item.received);
            const complete = remaining === 0;
            return <tr key={item.id} className={complete ? 'received-row' : ''}>
              <td><div className="inventory-name"><span>{item.name.slice(0, 1)}</span><div><strong>{item.name}</strong><small>{item.detail}</small></div></div></td>
              <td className="right"><strong>{item.ordered} {item.unit}</strong></td>
              <td className="right received-count">{item.received} {item.unit}</td>
              <td className={`right ${remaining ? 'remaining-count' : ''}`}>{remaining} {item.unit}</td>
              <td>{complete ? <StatusBadge tone="success">입고 완료</StatusBadge> : item.received > 0 ? <StatusBadge tone="warning">부분 입고</StatusBadge> : <StatusBadge tone="neutral">미입고</StatusBadge>}</td>
              <td className="right"><div className="receipt-input"><input type="number" min="0" max={remaining} step="0.1" value={incoming[item.id] ?? ''} disabled={complete} placeholder="0" onChange={(event) => setIncoming((current) => ({ ...current, [item.id]: Math.min(remaining, Number(event.target.value)) }))} /><span>{item.unit}</span></div></td>
            </tr>;
          })}</tbody>
        </table>
        <div className="receipt-memo"><label><span>입고 메모 <small>선택</small></span><input value={memo} onChange={(event) => setMemo(event.target.value)} placeholder="예: 대파 2단은 내일 추가 입고 예정" /></label></div>
        <div className="receipt-footer"><div><Icon name="alert" size={16} /><p><strong>부분 입고도 가능해요</strong><span>입고되지 않은 수량은 이후에 이어서 처리할 수 있습니다.</span></p></div><p>이번 입고 <strong>{inputTotal.toLocaleString()}</strong> 단위</p><button disabled={inputTotal <= 0} onClick={receive}><Icon name="check" size={17} /> 입고 처리</button></div>
      </section>
    </div>
  );
}

/** 발주 내역. 날짜별로 묶어서 보여줌 */
function OrderHistoryScreen() {
  const [orders, setOrders] = useState(orderHistorySeed);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [filter, setFilter] = useState<'전체' | OrderHistoryStatus>('전체');
  const selected = orders.find((order) => order.id === selectedId);

  if (selected) return <OrderHistoryDetail order={selected} onBack={() => setSelectedId(null)} onStatusChange={(status) => setOrders((current) => current.map((order) => order.id === selected.id ? { ...order, status } : order))} />;
  const visible = filter === '전체' ? orders : orders.filter((order) => order.status === filter);
  const grouped = visible.reduce<Record<string, OrderHistory[]>>((result, order) => ({ ...result, [order.date]: [...(result[order.date] || []), order] }), {});

  return (
    <div className="content order-history-page">
      <section className="page-heading"><div><p className="breadcrumb">홈 <Icon name="chevron" size={13} /> 발주 내역</p><h1>발주 내역</h1><p>거래처별 발주와 입고 진행 상태를 확인하세요.</p></div></section>
      {/* TODO: 요약 숫자, 조회 기간 하드코딩임 */}
      <section className="order-history-summary">
        <div><span><Icon name="history" size={20} /></span><p>이번 달 발주<strong>24<small>건</small></strong></p></div>
        <div><span><Icon name="inventory" size={20} /></span><p>입고 대기<strong>{orders.filter((order) => order.status !== '입고 완료').length}<small>건</small></strong></p></div>
        <div><span><Icon name="check" size={20} /></span><p>이번 달 발주 금액<strong>2,841,600<small>원</small></strong></p></div>
      </section>
      <div className="order-history-toolbar">
        <div>{(['전체', '발주됨', '부분 입고', '입고 완료'] as const).map((value) => <button className={filter === value ? 'active' : ''} onClick={() => setFilter(value)} key={value}>{value}<span>{value === '전체' ? orders.length : orders.filter((order) => order.status === value).length}</span></button>)}</div>
        <label className="history-period"><span>조회 기간</span><button>2025.05.01 – 2025.05.23 <Icon name="chevron" size={15} /></button></label>
      </div>
      <section className="grouped-orders">
        {Object.entries(grouped).map(([date, dateOrders]) => <div className="order-date-group" key={date}>
          <div className="order-group-date"><strong>{date}</strong><span>{dateOrders.length}개 거래처 · 총 {dateOrders.reduce((sum, order) => sum + order.amount, 0).toLocaleString()}원</span></div>
          <div className="order-history-table-wrap"><table className="order-history-table">
            <thead><tr><th>발주일</th><th>거래처</th><th className="right">품목 수</th><th className="right">발주 금액</th><th>상태</th><th>입고 예정</th><th /></tr></thead>
            <tbody>{dateOrders.map((order) => <tr key={order.id} onClick={() => setSelectedId(order.id)}>
              <td><strong>{order.time}</strong><small>OF-{order.id}</small></td>
              <td><span className="supplier-order-icon">{order.supplier.slice(0, 1)}</span><strong>{order.supplier}</strong></td>
              <td className="right">{order.itemCount}개</td><td className="right order-amount">{order.amount.toLocaleString()}원</td>
              <td><OrderStatusBadge status={order.status} /></td><td>{order.expectedDate}</td><td><button><Icon name="chevron" size={17} /></button></td>
            </tr>)}</tbody>
          </table></div>
        </div>)}
      </section>
    </div>
  );
}

/* ============================================================
 * 7. 대시보드 홈
 * ============================================================ */

const weeklySales = [
  { day: '5/17', label: '토', value: 1280000 },
  { day: '5/18', label: '일', value: 1050000 },
  { day: '5/19', label: '월', value: 1420000 },
  { day: '5/20', label: '화', value: 1580000 },
  { day: '5/21', label: '수', value: 1490000 },
  { day: '5/22', label: '목', value: 1760000 },
  { day: '5/23', label: '금', value: 1920000 },
];

/**
 * SVG로 직접 그린 선 그래프
 * TODO: y축 범위 하드코딩이라 데이터 크면 밖으로 나감. recharts 쓰는 게 나을 듯
 */
function SalesLineChart() {
  const width = 700, height = 230, left = 52, right = 20, top = 18, bottom = 40, max = 2000000, min = 800000;
  const x = (index: number) => left + (index * (width - left - right)) / (weeklySales.length - 1);
  const y = (value: number) => top + ((max - value) / (max - min)) * (height - top - bottom);
  const points = weeklySales.map((entry, index) => `${x(index)},${y(entry.value)}`).join(' ');
  const areaPoints = `${left},${height - bottom} ${points} ${width - right},${height - bottom}`;
  return <div className="sales-chart-wrap"><svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="최근 7일 판매 금액 선 그래프">
    <defs><linearGradient id="salesArea" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#3b82e6" stopOpacity=".22" /><stop offset="100%" stopColor="#3b82e6" stopOpacity=".01" /></linearGradient></defs>
    {[800000, 1200000, 1600000, 2000000].map((value) => <g key={value}><line x1={left} x2={width - right} y1={y(value)} y2={y(value)} stroke="#e9edf2" strokeDasharray="3 4" /><text x={left - 10} y={y(value) + 3} textAnchor="end">{value / 10000}만</text></g>)}
    <polygon points={areaPoints} fill="url(#salesArea)" /><polyline points={points} fill="none" stroke="#2873da" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    {weeklySales.map((entry, index) => <g key={entry.day}><circle cx={x(index)} cy={y(entry.value)} r="7" fill="white" stroke="#2873da" strokeWidth="3" /><text x={x(index)} y={height - 17} textAnchor="middle">{entry.day} ({entry.label})</text>{index === weeklySales.length - 1 && <g><rect x={x(index) - 43} y={y(entry.value) - 37} width="86" height="25" rx="6" fill="#1f5fb8" /><text className="chart-value" x={x(index)} y={y(entry.value) - 21} textAnchor="middle">192만원</text></g>}</g>)}
  </svg></div>;
}

/**
 * 대시보드 홈
 * TODO: 숫자 전부 하드코딩임. 대시보드 API 붙이기
 */
function HomeDashboard({ onNavigate }: { onNavigate: (menu: string) => void }) {
  const shortages = [
    { name: '대파', detail: '국내산 · 1단', stock: '2단', safety: '5단', percent: 40 },
    { name: '두부', detail: '찌개용 · 300g', stock: '8개', safety: '10개', percent: 80 },
    { name: '계란', detail: '대란 · 30구', stock: '1판', safety: '3판', percent: 33 },
  ];
  return <div className="content home-dashboard">
    <section className="home-welcome"><div><p>2025년 5월 23일 금요일</p><h1>안녕하세요, 김사장님</h1><span>오늘 매장 운영에 필요한 내용을 한눈에 확인하세요.</span></div><div className="weather-chip"><span>비</span><p>서울 마포구<strong>18°C · 오후 비 예보</strong></p></div></section>
    <section className="home-metrics">
      <article className="home-metric draft-metric"><div className="home-metric-top"><span className="home-metric-icon"><Icon name="draft" size={23} /></span><StatusBadge tone="warning">대기 중</StatusBadge></div><p>오늘의 발주 초안</p><div className="home-metric-value"><strong>8</strong><small>개 품목</small><span>예상 287,400원</span></div><button onClick={() => onNavigate('발주 초안')}>확인하러 가기 <Icon name="arrow" size={16} /></button></article>
      <article className="home-metric shortage-metric"><div className="home-metric-top"><span className="home-metric-icon"><Icon name="alert" size={23} /></span><small>확인 필요</small></div><p>재고 부족 품목</p><div className="home-metric-value"><strong>3</strong><small>개</small><span>안전재고 미만</span></div><button onClick={() => onNavigate('재고')}>재고 확인하기 <Icon name="chevron" size={15} /></button></article>
      <article className="home-metric weekly-cost-metric"><div className="home-metric-top"><span className="home-metric-icon"><Icon name="history" size={23} /></span><small className="cost-change">지난주보다 6.2% 절감</small></div><p>이번 주 발주 금액</p><div className="home-metric-value"><strong>1,284,600</strong><small>원</small></div><button onClick={() => onNavigate('발주 내역')}>발주 내역 보기 <Icon name="chevron" size={15} /></button></article>
    </section>
    <section className="home-main-grid">
      <article className="home-section-card shortage-list-card"><div className="home-card-heading"><div><h2>재고 부족 품목</h2><p>안전재고보다 적게 남은 품목이에요.</p></div><button onClick={() => onNavigate('재고')}>전체 보기 <Icon name="chevron" size={15} /></button></div><div className="home-shortage-list">
        {shortages.map((item) => <div key={item.name}><span className="shortage-item-icon">{item.name.slice(0, 1)}</span><div className="shortage-item-name"><strong>{item.name}</strong><small>{item.detail}</small></div><div className="shortage-level"><span><small>현재 {item.stock}</small><b>안전재고 {item.safety}</b></span><div><i style={{ width: `${item.percent}%` }} /></div></div><StatusBadge tone="warning">부족</StatusBadge></div>)}
      </div><div className="shortage-tip"><Icon name="sparkle" size={17} /><p><strong>오늘 발주 초안에 모두 포함했어요</strong><span>AI가 부족한 재고를 반영해 추천 수량을 계산했습니다.</span></p></div></article>
      <article className="home-section-card sales-trend-card"><div className="home-card-heading"><div><h2>최근 7일 판매 추이</h2><p>일별 총 판매 금액을 보여드려요.</p></div><div className="sales-trend-total"><span>7일 총 판매</span><strong>1,050<small>만원</small></strong></div></div><div className="trend-summary"><span><i /> 일별 판매 금액</span><p>전주 대비 <strong>+8.4%</strong></p></div><SalesLineChart /></article>
    </section>
    <section className="home-footer-note"><Icon name="sparkle" size={18} /><div><strong>오더핏 AI가 매일 오전 6시에 발주 초안을 만들어요</strong><p>판매 데이터와 재고를 꾸준히 등록할수록 추천이 더 정확해집니다.</p></div><button onClick={() => onNavigate('판매 업로드')}>판매 데이터 업로드 <Icon name="chevron" size={15} /></button></section>
  </div>;
}

/* ============================================================
 * 7-1. 매장 설정
 * ============================================================ */

/**
 * 매장 설정. 매장 등록이랑 같은 CSS 씀
 * TODO: 매장 조회/수정 API 붙이기
 */
function StoreSettings() {
  const [storeName, setStoreName] = useState('맛있는 한상 본점');
  const [businessType, setBusinessType] = useState('한식');
  const [address, setAddress] = useState('서울특별시 마포구 월드컵북로 21');
  const [saved, setSaved] = useState(false);

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaved(true);
  };

  return (
    <div className="content store-settings">
      <section className="page-heading">
        <div><p className="breadcrumb">홈 <Icon name="chevron" size={13} /> 매장 설정</p><h1>매장 설정</h1><p>매장 기본 정보를 확인하고 수정하세요.</p></div>
      </section>
      {saved && <div className="receipt-success"><Icon name="check" size={18} /><span>매장 정보가 저장됐어요.</span><button onClick={() => setSaved(false)} aria-label="안내 닫기"><Icon name="close" size={15} /></button></div>}
      <form className="store-form" onSubmit={submit} onChange={() => setSaved(false)}>
        <label className="onboarding-field" htmlFor="settings-store-name">
          <span>매장명 <em>필수</em></span>
          <input id="settings-store-name" value={storeName} onChange={(event) => setStoreName(event.target.value)} required />
        </label>
        <fieldset className="business-field">
          <legend>업종 <em>필수</em></legend>
          <div className="business-options">
            {businessTypes.map((type) => (
              <button type="button" key={type} className={businessType === type ? 'selected' : ''} onClick={() => { setBusinessType(type); setSaved(false); }}>
                {businessType === type && <Icon name="check" size={15} />}{type}
              </button>
            ))}
          </div>
        </fieldset>
        <label className="onboarding-field" htmlFor="settings-address">
          <span>매장 주소 <em>필수</em></span>
          <div className="address-input">
            <input id="settings-address" value={address} readOnly required />
            {/* TODO: 주소 검색 붙이기 (react-daum-postcode) */}
            <button type="button" onClick={() => { setAddress('서울특별시 마포구 양화로 45'); setSaved(false); }}>주소 검색</button>
          </div>
          <small>주소를 바꾸면 날씨·상권 데이터도 새 주소 기준으로 다시 반영돼요.</small>
        </label>
        <div className="settings-actions"><button className="onboarding-submit" type="submit">변경 내용 저장</button></div>
      </form>
    </div>
  );
}

/* ============================================================
 * 8. 레이아웃 — 사이드바 + 상단바 + 화면 전환
 * ============================================================ */

/** 로그인 후 전체 틀 (사이드바 + 상단바) */
function Dashboard() {
  const [activeMenu, setActiveMenu] = useState('홈');

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><span /><span /><span /></div>
          <span>OrderFit</span>
        </div>
        <nav aria-label="주요 메뉴">
          {menuItems.map((item) => (
            <button key={item.label} className={`nav-item ${activeMenu === item.label ? 'active' : ''}`} onClick={() => setActiveMenu(item.label)}>
              <Icon name={item.icon} />
              <span>{item.label}</span>
              {item.count && <em>{item.count}</em>}
            </button>
          ))}
        </nav>
        {/* TODO: 고객센터 번호 예시임 */}
        <div className="sidebar-help">
          <div className="help-icon">?</div>
          <strong>도움이 필요하신가요?</strong>
          <p>평일 09:00–18:00</p>
          <button>고객센터 02-1234-5678</button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          {/* TODO: 매장 선택, 알림, 프로필 메뉴 다 모양만 있음 */}
          <div className="store-selector">
            <span className="store-avatar">맛</span>
            <div><small>현재 매장</small><strong>맛있는 한상 본점</strong></div>
            <Icon name="chevron" size={18} />
          </div>
          <div className="header-actions">
            <button className="notification" aria-label="알림"><Icon name="bell" /><span /></button>
            <div className="divider" />
            <div className="profile"><span>김</span><div><strong>김사장님</strong><small>대표 관리자</small></div><Icon name="chevron" size={17} /></div>
          </div>
        </header>

        {/* 메뉴에 맞는 화면 보여줌 */}
        {activeMenu === '홈' ? <HomeDashboard onNavigate={setActiveMenu} />
          : activeMenu === '발주 초안' ? <DraftsScreen />
          : activeMenu === '발주 내역' ? <OrderHistoryScreen />
          : activeMenu === '재고' ? <InventoryStatus />
          : activeMenu === '품목 관리' ? <ItemsManagement />
          : activeMenu === '판매 업로드' ? <SalesUpload />
          : <StoreSettings />}
      </main>
    </div>
  );
}

/* ============================================================
 * 9. 로그인 · 회원가입
 * ============================================================ */

type AuthMode = 'login' | 'signup';

function PasswordField({ id, label, placeholder, autoComplete }: { id: string; label: string; placeholder: string; autoComplete: string }) {
  const [visible, setVisible] = useState(false);
  return (
    <label className="auth-field" htmlFor={id}>
      <span>{label}</span>
      <div className="password-wrap">
        <input id={id} name={id} type={visible ? 'text' : 'password'} placeholder={placeholder} autoComplete={autoComplete} required minLength={8} />
        <button type="button" aria-label={visible ? '비밀번호 숨기기' : '비밀번호 보기'} onClick={() => setVisible((current) => !current)}>
          <Icon name="eye" size={20} />
        </button>
      </div>
    </label>
  );
}

function AuthScreen({ mode, onModeChange, onSuccess }: { mode: AuthMode; onModeChange: (mode: AuthMode) => void; onSuccess: () => void }) {
  const isSignup = mode === 'signup';
  const [error, setError] = useState('');

  // TODO: 로그인/회원가입 API 붙이고 JWT 저장하기
  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (isSignup && form.get('password') !== form.get('password-confirm')) {
      setError('비밀번호가 일치하지 않습니다. 다시 확인해주세요.');
      return;
    }
    setError('');
    onSuccess();
  };

  return (
    <main className="auth-page">
      <section className="auth-intro">
        <div className="auth-brand">
          <div className="brand-mark"><span /><span /><span /></div>
          <span>OrderFit</span>
        </div>
        <div className="intro-content">
          <div className="intro-badge"><Icon name="sparkle" size={16} /> 사장님을 위한 AI 자동발주</div>
          <h1>AI가 내일 발주량을<br /><em>추천해드려요</em></h1>
          <p>판매 데이터와 재고를 분석해 꼭 필요한 만큼만 알려드려요.<br />복잡한 발주 업무는 오더핏에 맡기세요.</p>
          <div className="intro-points">
            <div><span><Icon name="check" size={18} /></span><p><strong>매일 자동으로 만드는 발주 초안</strong><small>AI가 예상 판매량을 분석해 준비해요</small></p></div>
            <div><span><Icon name="check" size={18} /></span><p><strong>한눈에 확인하는 재고 현황</strong><small>부족한 품목을 놓치지 않게 알려드려요</small></p></div>
            <div><span><Icon name="check" size={18} /></span><p><strong>낭비 없이 꼭 필요한 만큼만</strong><small>과잉 재고와 식자재 비용을 줄여드려요</small></p></div>
          </div>
        </div>
        <p className="auth-copyright">© 2025 OrderFit. 사장님의 든든한 발주 파트너</p>
      </section>

      <section className="auth-form-side">
        <div className={`auth-panel ${isSignup ? 'signup-panel' : ''}`}>
          {isSignup && <button className="auth-back" type="button" onClick={() => onModeChange('login')}><Icon name="arrow" size={18} /> 로그인으로 돌아가기</button>}
          <div className="auth-title">
            <span className="mobile-auth-logo">OrderFit</span>
            <h2>{isSignup ? '오더핏 시작하기' : '다시 만나 반가워요'}</h2>
            <p>{isSignup ? '가입하고 내일부터 더 간편하게 발주하세요.' : '매장 관리를 계속하려면 로그인해주세요.'}</p>
          </div>

          <form onSubmit={submit}>
            {isSignup && (
              <label className="auth-field" htmlFor="name">
                <span>이름</span>
                <input id="name" name="name" type="text" placeholder="사장님 성함을 입력해주세요" autoComplete="name" required />
              </label>
            )}
            <label className="auth-field" htmlFor="email">
              <span>이메일</span>
              <input id="email" name="email" type="email" placeholder="example@email.com" autoComplete="email" required />
            </label>
            <PasswordField id="password" label="비밀번호" placeholder={isSignup ? '8자 이상 입력해주세요' : '비밀번호를 입력해주세요'} autoComplete={isSignup ? 'new-password' : 'current-password'} />
            {isSignup && <PasswordField id="password-confirm" label="비밀번호 확인" placeholder="비밀번호를 한 번 더 입력해주세요" autoComplete="new-password" />}

            {/* 로그인 유지, 비번 찾기는 모양만 있음 */}
            {!isSignup && (
              <div className="auth-options">
                <label><input type="checkbox" /> <span>로그인 상태 유지</span></label>
                <button type="button">비밀번호를 잊으셨나요?</button>
              </div>
            )}
            {error && <p className="auth-error"><Icon name="alert" size={16} />{error}</p>}
            {isSignup && <p className="terms-copy">가입하면 오더핏의 <button type="button">이용약관</button> 및 <button type="button">개인정보 처리방침</button>에 동의하게 됩니다.</p>}
            <button className="auth-submit" type="submit">{isSignup ? '회원가입하고 시작하기' : '로그인'}</button>
          </form>

          <div className="auth-switch">
            <span>{isSignup ? '이미 계정이 있으신가요?' : '아직 오더핏 계정이 없으신가요?'}</span>
            <button type="button" onClick={() => { setError(''); onModeChange(isSignup ? 'login' : 'signup'); }}>
              {isSignup ? '로그인' : '회원가입'}
            </button>
          </div>
          {!isSignup && <div className="auth-help">로그인에 어려움이 있으신가요? <strong>고객센터 02-1234-5678</strong></div>}
        </div>
      </section>
    </main>
  );
}

/* ============================================================
 * 10. 매장 등록 (첫 로그인 후 온보딩, 2단계)
 * ============================================================ */

/** 업종 목록 */
const businessTypes = ['한식', '카페', '분식', '중식', '일식', '양식', '기타'];

/**
 * 매장 등록 (1단계 입력 → 2단계 완료)
 * TODO: 매장 등록 API 붙이기
 */
function StoreOnboarding({ onComplete }: { onComplete: () => void }) {
  const [step, setStep] = useState<1 | 2>(1);
  const [businessType, setBusinessType] = useState('한식');
  const [address, setAddress] = useState('');
  const [storeName, setStoreName] = useState('');

  // TODO: 가짜 주소 검색임. 카카오 우편번호 붙이기
  const searchAddress = () => {
    setAddress('서울특별시 마포구 월드컵북로 21');
  };

  if (step === 2) {
    return (
      <main className="onboarding-page">
        <header className="onboarding-header">
          <div className="onboarding-logo"><div className="brand-mark"><span /><span /><span /></div><b>OrderFit</b></div>
          <button>도움이 필요하신가요? <strong>고객센터</strong></button>
        </header>
        <section className="onboarding-shell">
          <div className="onboarding-progress">
            <span>매장 등록</span><strong>2 / 2</strong>
            <div><i className="complete" /><i className="active" /></div>
          </div>
          <div className="completion-card">
            <div className="completion-check"><Icon name="check" size={34} /></div>
            <p className="eyebrow">매장 등록 완료</p>
            <h1>오더핏을 시작할 준비가 됐어요</h1>
            <p><strong>{storeName || '맛있는 한상'}</strong>의 기본 정보가 등록되었습니다.<br />이제 품목과 판매 데이터를 등록하면 AI가 발주량을 추천해드려요.</p>
            <div className="registered-store">
              <span className="registered-icon"><Icon name="home" size={22} /></span>
              <div><small>등록된 매장</small><strong>{storeName || '맛있는 한상'}</strong><p>{businessType} · {address}</p></div>
            </div>
            <button className="onboarding-submit" onClick={onComplete}>오더핏 시작하기 <Icon name="arrow" size={19} /></button>
            <button className="edit-store" onClick={() => setStep(1)}>매장 정보 다시 수정하기</button>
          </div>
        </section>
      </main>
    );
  }

  return (
    <main className="onboarding-page">
      <header className="onboarding-header">
        <div className="onboarding-logo"><div className="brand-mark"><span /><span /><span /></div><b>OrderFit</b></div>
        <button>도움이 필요하신가요? <strong>고객센터</strong></button>
      </header>
      <section className="onboarding-shell">
        <div className="onboarding-progress">
          <span>매장 등록</span><strong>1 / 2</strong>
          <div><i className="active" /><i /></div>
        </div>

        <div className="onboarding-title">
          <div className="store-icon"><Icon name="home" size={26} /></div>
          <h1>운영 중인 매장을 알려주세요</h1>
          <p>정확한 발주 추천을 위해 기본 매장 정보가 필요해요.</p>
        </div>

        <form className="store-form" onSubmit={(event) => { event.preventDefault(); setStep(2); }}>
          <label className="onboarding-field" htmlFor="store-name">
            <span>매장명 <em>필수</em></span>
            <input id="store-name" value={storeName} onChange={(event) => setStoreName(event.target.value)} placeholder="예: 맛있는 한상 본점" required />
            <small>사업자등록증에 등록된 상호명 또는 매장명을 입력해주세요.</small>
          </label>

          <fieldset className="business-field">
            <legend>업종 <em>필수</em></legend>
            <div className="business-options">
              {businessTypes.map((type) => (
                <button type="button" key={type} className={businessType === type ? 'selected' : ''} onClick={() => setBusinessType(type)}>
                  {businessType === type && <Icon name="check" size={15} />}{type}
                </button>
              ))}
            </div>
          </fieldset>

          <label className="onboarding-field" htmlFor="store-address">
            <span>매장 주소 <em>필수</em></span>
            <div className="address-input">
              <input id="store-address" value={address} onChange={(event) => setAddress(event.target.value)} placeholder="주소 검색을 눌러주세요" required />
              <button type="button" onClick={searchAddress}>주소 검색</button>
            </div>
            {address && <div className="address-selected"><Icon name="check" size={15} /> 주소가 입력되었습니다.</div>}
          </label>

          <div className="onboarding-notice">
            <Icon name="sparkle" size={19} />
            <p><strong>입력한 정보는 이렇게 활용돼요</strong><span>업종과 지역별 판매 패턴을 분석해 우리 매장에 더 정확한 발주량을 추천합니다.</span></p>
          </div>

          <button className="onboarding-submit" type="submit">다음 단계로 <Icon name="arrow" size={19} /></button>
        </form>
        <p className="onboarding-safe"><Icon name="check" size={14} /> 입력한 정보는 안전하게 보호되며 서비스 제공 목적으로만 사용됩니다.</p>
      </section>
    </main>
  );
}

/* ============================================================
 * 11. App — 진입점
 * ============================================================ */

/**
 * 로그인 → 매장 등록 → 대시보드 순서로 상태값으로만 바꿈
 * TODO: 로그인해도 매번 매장 등록으로 감. 매장 있으면 바로 대시보드로 보내기
 */
export default function App() {
  const [authMode, setAuthMode] = useState<AuthMode>('login');
  const [screen, setScreen] = useState<'auth' | 'onboarding' | 'dashboard'>('auth');

  if (screen === 'dashboard') return <Dashboard />;
  if (screen === 'onboarding') return <StoreOnboarding onComplete={() => setScreen('dashboard')} />;
  return <AuthScreen mode={authMode} onModeChange={setAuthMode} onSuccess={() => setScreen('onboarding')} />;
}
