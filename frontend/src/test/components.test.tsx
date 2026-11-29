import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { Button } from '../components/Button';
import { TextArea } from '../components/TextArea';
import { VerdictStamp } from '../components/VerdictStamp';
import { QuoteMark } from '../components/QuoteMark';
import { RequirementTable } from '../components/RequirementTable';
import { SourcePane } from '../components/SourcePane';
import { SkillEvidence } from '../components/SkillEvidence';
import { DataTable } from '../components/DataTable';
import { Skeleton } from '../components/Skeleton';
import { ErrorBanner } from '../components/ErrorBanner';
import { EmptyState } from '../components/EmptyState';
import { NotStatedTag } from '../components/NotStatedTag';
import type { ColumnDef } from '@tanstack/react-table';

describe('UI Core Components', () => {
  describe('Button', () => {
    it('renders and responds to clicks', () => {
      const onClick = vi.fn();
      render(<Button onClick={onClick}>Test Button</Button>);
      const btn = screen.getByTestId('button');
      expect(btn).toBeInTheDocument();
      expect(btn).toHaveTextContent('Test Button');
      fireEvent.click(btn);
      expect(onClick).toHaveBeenCalledTimes(1);
    });

    it('disables button when loading or disabled prop is passed', () => {
      const onClick = vi.fn();
      render(<Button loading disabled onClick={onClick}>Loading</Button>);
      const btn = screen.getByTestId('button');
      expect(btn).toBeDisabled();
      fireEvent.click(btn);
      expect(onClick).not.toHaveBeenCalled();
    });
  });

  describe('TextArea', () => {
    it('renders label, character counter, and handles value changes', () => {
      const onChange = vi.fn();
      render(
        <TextArea
          label="Job Description"
          value="Test content"
          minChars={20}
          maxChars={100}
          onChange={onChange}
        />
      );
      expect(screen.getByText('Job Description')).toBeInTheDocument();
      const counter = screen.getByTestId('textarea-counter');
      expect(counter).toHaveTextContent('12 / 100 chars');

      const textarea = screen.getByTestId('textarea');
      fireEvent.blur(textarea);
      // Min chars error should appear after blur
      expect(screen.getByTestId('textarea-error')).toHaveTextContent('Minimum 20 characters required');
    });
  });

  describe('VerdictStamp', () => {
    it('renders ELIGIBLE with status pairing', () => {
      render(<VerdictStamp verdict="eligible" />);
      const stamp = screen.getByTestId('verdict-stamp');
      expect(stamp).toHaveTextContent('ELIGIBLE');
      expect(stamp).toHaveTextContent('Hard requirements verified');
    });

    it('renders NOT ELIGIBLE with status pairing', () => {
      render(<VerdictStamp verdict="not_eligible" />);
      const stamp = screen.getByTestId('verdict-stamp');
      expect(stamp).toHaveTextContent('NOT ELIGIBLE');
      expect(stamp).toHaveTextContent('Disqualifying criteria found');
    });

    it('renders UNCLEAR with status pairing', () => {
      render(<VerdictStamp verdict="unclear" />);
      const stamp = screen.getByTestId('verdict-stamp');
      expect(stamp).toHaveTextContent('UNCLEAR');
      expect(stamp).toHaveTextContent('Information not stated or inconclusive');
    });
  });

  describe('QuoteMark', () => {
    it('renders quote text and invokes onHover', () => {
      const onHover = vi.fn();
      render(<QuoteMark quote="Must be located in Bengaluru" onHover={onHover} />);
      const mark = screen.getByTestId('quote-mark');
      expect(mark).toHaveTextContent('Must be located in Bengaluru');
      fireEvent.mouseEnter(mark);
      expect(onHover).toHaveBeenCalledWith('Must be located in Bengaluru');
      fireEvent.mouseLeave(mark);
      expect(onHover).toHaveBeenCalledWith(null);
    });
  });

  describe('RequirementTable', () => {
    it('renders requirement items with status and quote mark', () => {
      const onHover = vi.fn();
      render(
        <RequirementTable
          requirements={[
            {
              requirement: 'Must reside in London',
              type: 'location',
              importance: 'required',
              your_value: 'London',
              status: 'met',
              posting_quote: 'Role strictly based in London',
            },
          ]}
          onQuoteHover={onHover}
        />
      );
      expect(screen.getByTestId('requirement-table')).toBeInTheDocument();
      expect(screen.getByText('Must reside in London')).toBeInTheDocument();
      expect(screen.getByText('MET')).toBeInTheDocument();
      expect(screen.getByText('Role strictly based in London')).toBeInTheDocument();
    });
  });

  describe('SourcePane', () => {
    it('renders source text and highlights verified spans', () => {
      const text = 'We need a Senior Python Developer with FastAPI skills.';
      const highlights = [
        { start: 10, end: 33, quote: 'Senior Python Developer', type: 'role' },
      ];
      render(<SourcePane text={text} highlights={highlights} activeQuote="Senior Python Developer" />);
      expect(screen.getByTestId('source-pane')).toBeInTheDocument();
      const highlightSpan = screen.getByTestId('highlight-span');
      expect(highlightSpan).toHaveTextContent('Senior Python Developer');
    });
  });

  describe('SkillEvidence', () => {
    it('renders skill counts without percentages and lists skills', () => {
      const evidence = {
        required_evidenced: 3,
        required_total: 4,
        preferred_evidenced: 1,
        preferred_total: 2,
        evidenced_skills: ['Python', 'SQL', 'FastAPI'],
        not_evidenced_skills: ['Docker'],
      };
      const { container } = render(<SkillEvidence evidence={evidence} />);
      expect(screen.getByTestId('required-skills-count')).toHaveTextContent('Required: 3 / 4 evidenced');
      expect(screen.getByTestId('preferred-skills-count')).toHaveTextContent('Preferred: 1 / 2 evidenced');
      expect(screen.getByText('Python')).toBeInTheDocument();
      expect(screen.getByText('Docker')).toBeInTheDocument();

      // STRICT RULE 5: No percentage displayed anywhere
      expect(container.textContent).not.toMatch(/%/);
      expect(container.textContent).toContain('Not evidenced');
    });
  });

  describe('DataTable', () => {
    interface TestRow {
      id: number;
      name: string;
    }
    const columns: ColumnDef<TestRow, unknown>[] = [
      { accessorKey: 'id', header: 'ID' },
      { accessorKey: 'name', header: 'Name' },
    ];
    const data: TestRow[] = [
      { id: 1, name: 'Alice' },
      { id: 2, name: 'Bob' },
    ];

    it('renders table headers and rows with sortable aria headers', () => {
      render(<DataTable data={data} columns={columns} />);
      const table = screen.getByTestId('data-table');
      expect(table).toBeInTheDocument();
      expect(screen.getByText('Alice')).toBeInTheDocument();
      expect(screen.getByText('Bob')).toBeInTheDocument();

      const headers = screen.getAllByRole('columnheader');
      expect(headers[0]).toHaveAttribute('aria-sort');
    });
  });

  describe('Skeleton', () => {
    it('renders loading counter', () => {
      render(<Skeleton counter={14} />);
      const skeleton = screen.getByTestId('skeleton');
      expect(skeleton).toHaveTextContent('Elapsed: 14s');
      expect(skeleton).toHaveTextContent('(first load may take up to a minute)');
    });
  });

  describe('ErrorBanner', () => {
    it('renders error message and handles retry', () => {
      const onRetry = vi.fn();
      render(<ErrorBanner message="Network failure" onRetry={onRetry} />);
      expect(screen.getByTestId('error-banner')).toHaveTextContent('Network failure');
      const retryBtn = screen.getByTestId('retry-button');
      fireEvent.click(retryBtn);
      expect(onRetry).toHaveBeenCalledTimes(1);
    });

    it('renders daily budget message when status is 503', () => {
      render(<ErrorBanner message="Service Unavailable" status={503} />);
      expect(screen.getByTestId('error-banner')).toHaveTextContent('Daily evaluation budget reached');
    });
  });

  describe('EmptyState', () => {
    it('renders title and description', () => {
      render(<EmptyState title="No jobs loaded" description="Please paste a posting to evaluate." />);
      const empty = screen.getByTestId('empty-state');
      expect(empty).toHaveTextContent('No jobs loaded');
      expect(empty).toHaveTextContent('Please paste a posting to evaluate.');
    });
  });

  describe('NotStatedTag', () => {
    it('renders tag with exact text', () => {
      render(<NotStatedTag />);
      const tag = screen.getByTestId('not-stated-tag');
      expect(tag).toHaveTextContent('Eligibility not stated');
    });
  });
});
