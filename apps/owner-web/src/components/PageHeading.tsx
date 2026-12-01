import type { ReactNode } from 'react';
import { Icon } from './Icon';

/** 화면 맨 위 제목 (홈 > 화면이름, 제목, 설명, 오른쪽 버튼) */
export function PageHeading({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return (
    <section className="page-heading">
      <div>
        <p className="breadcrumb">홈 <Icon name="chevron" size={13} /> {title}</p>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {action}
    </section>
  );
}
