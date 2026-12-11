import React, {useEffect, useRef} from 'react';

import {useStore} from '@/states/store';
import {useSubmissionsQuery} from '@/hooks';
import {Day, IssueFilterMode, SubmissionFilters} from '@/interfaces/Submission';
import {trackUmamiEvent} from '@/utils';

import {Spinner} from '@/components/shared-ui/spinner';

import {formatDateRange} from '../filter-date-range/utils';
import {issueLabels, parkingDurationLabels} from '../filter-labels';
import styles from './report-summary.module.scss';

import warningIcon from '@/assets/icons/exclamation-triangle.svg';

const dayLabels: Record<Day, string> = {
  [Day.Monday]: 'Monday',
  [Day.Tuesday]: 'Tuesday',
  [Day.Wednesday]: 'Wednesday',
  [Day.Thursday]: 'Thursday',
  [Day.Friday]: 'Friday',
  [Day.Saturday]: 'Saturday',
  [Day.Sunday]: 'Sunday',
};

const issuePrefixes = {
  [IssueFilterMode.Any]: '',
  [IssueFilterMode.All]: 'Match all: ',
  [IssueFilterMode.Exclude]: 'Exclude: ',
};

export function ReportSummary({onReady}: {onReady?: () => void}) {
  const {isLoading} = useSubmissionsQuery();
  const {submissions, filters, setFilters} = useStore(state => ({
    submissions: state.submissions,
    filters: state.filters,
    setFilters: state.setFilters,
  }));

  const statusRef = useRef<HTMLDivElement>(null);
  const hasFiredReadyRef = useRef(false);
  useEffect(() => {
    // Guard against calling onReady multiple times
    if (!isLoading && !hasFiredReadyRef.current) {
      hasFiredReadyRef.current = true;
      onReady?.(); // Call onReady only once when all data is fetched
    }
  }, [isLoading, onReady]);

  if (isLoading) {
    return (
      <div className={styles.loading}>
        <Spinner label="Loading reports..." />
      </div>
    );
  }

  const {dateRange, issues, issueFilterMode, parkingDuration, day} = filters;
  const hasDateFilter = dateRange.from !== null || dateRange.to !== null;
  const dateLabel = formatDateRange(dateRange);
  const activeFilters: {
    key: string;
    label: string;
    clear: Partial<SubmissionFilters>;
  }[] = [];

  if (hasDateFilter) {
    activeFilters.push({
      key: 'date_range',
      label: dateLabel,
      clear: {dateRange: {from: null, to: null}, dateRangeInterval: null},
    });
  }

  for (const issue of issues) {
    activeFilters.push({
      key: `issue_${issue}`,
      label: `${issuePrefixes[issueFilterMode]}${issueLabels[issue]}`,
      clear: {issues: issues.filter(value => value !== issue)},
    });
  }

  for (const duration of parkingDuration) {
    activeFilters.push({
      key: `duration_${duration}`,
      label: parkingDurationLabels[duration],
      clear: {
        parkingDuration: parkingDuration.filter(value => value !== duration),
      },
    });
  }

  if (day !== null) {
    activeFilters.push({
      key: 'day',
      label: dayLabels[day],
      clear: {day: null},
    });
  }

  return (
    <section aria-label="Report summary" className={styles.summary}>
      <div
        ref={statusRef}
        role="status"
        tabIndex={-1}
        className={styles.status}
      >
        {submissions.length > 0 ? (
          <span
            className={styles.entryCount}
            data-testid="report-summary-count"
          >
            {submissions.length.toLocaleString('en-CA')}
          </span>
        ) : (
          <img className={styles.warningIcon} src={warningIcon.src} alt="" />
        )}
        <span data-testid="report-summary-label">
          {submissions.length > 0
            ? ` reports${activeFilters.length ? ' (filtered)' : ''}`
            : 'No reports match filter criteria'}
        </span>
      </div>
      {!hasDateFilter && <div>{dateLabel}</div>}
      {activeFilters.length > 0 && (
        <ul role="list" aria-label="Active filters" className={styles.filters}>
          {activeFilters.map(({key, label, clear}) => (
            <li key={key}>
              <button
                type="button"
                aria-label={`Remove filter: ${label}`}
                className={styles.filter}
                onClick={() => {
                  // The clicked button is about to disappear.
                  statusRef.current?.focus();
                  setFilters(clear);
                  trackUmamiEvent('remove_filter', {filter: key});
                }}
              >
                {label} <span aria-hidden="true">×</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
