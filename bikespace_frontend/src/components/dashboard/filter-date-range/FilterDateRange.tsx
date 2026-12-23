import {useState} from 'react';

import {DateRangeInterval} from '@/interfaces/Submission';
import {trackUmamiEvent} from '@/utils';
import {useStore} from '@/states/store';
import {SidebarSelect} from '@/components/shared-ui/sidebar-select';
import {
  SidebarDetailsDisclosure,
  SidebarDetailsContent,
} from '@/components/shared-ui/sidebar-details-disclosure';

import {formatDateRange, getDateRangeFromInterval} from './utils';
import {FilterDateRangeCustom} from '../filter-date-range-custom';

export function FilterDateRange() {
  /* c8 ignore next 7 */
  const {dateRange, dateRangeInterval, setFilters} = useStore(state => ({
    dateRange: state.filters.dateRange,
    dateRangeInterval: state.filters.dateRangeInterval,
    setFilters: state.setFilters,
  }));

  const [customDraftFor, setCustomDraftFor] = useState<typeof dateRange | null>(
    null
  );
  const customRangeApplied =
    dateRangeInterval === DateRangeInterval.CustomRange;
  const showCustomRange = customRangeApplied || customDraftFor === dateRange;

  const handleChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const value = e.currentTarget.value as DateRangeInterval;

    if (value === DateRangeInterval.CustomRange) {
      setCustomDraftFor(dateRange);
    } else {
      setCustomDraftFor(null);
      const range = getDateRangeFromInterval(value);

      setFilters({
        dateRange: range,
        dateRangeInterval: value,
      });

      trackUmamiEvent('datefilter', {
        from: dateRange.from ?? '',
        to: dateRange.to ?? '',
        interval: value,
      });
    }
  };

  return (
    <SidebarDetailsDisclosure open>
      <summary>Date Range</summary>
      <SidebarDetailsContent>
        <div style={{margin: '4px 0'}}>
          <div>
            <strong>Showing:</strong>
          </div>
          <div>{formatDateRange(dateRange)}</div>
        </div>
        <div style={{margin: '4px 0'}}>
          <label htmlFor="filter-date-range-select">
            <strong>Select:</strong>
          </label>
          <SidebarSelect
            name="dateRange"
            id="filter-date-range-select"
            value={
              showCustomRange
                ? DateRangeInterval.CustomRange
                : dateRangeInterval || DateRangeInterval.AllDates
            }
            onChange={handleChange}
          >
            {dateRangeOptGroups.map(group => (
              <optgroup label={group.label} key={group.label}>
                {group.options.map(option => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </optgroup>
            ))}
          </SidebarSelect>
        </div>
        {showCustomRange && (
          <div data-testid="FilterDateRangeCustom">
            <FilterDateRangeCustom
              initialRange={customRangeApplied ? dateRange : undefined}
            />
          </div>
        )}
      </SidebarDetailsContent>
    </SidebarDetailsDisclosure>
  );
}

const dateRangeOptGroups = [
  {
    label: 'All Dates',
    options: [
      {
        label: 'All Dates',
        value: DateRangeInterval.AllDates,
      },
    ],
  },
  {
    label: 'Days',
    options: [
      {
        label: 'Last 7 days',
        value: DateRangeInterval.Last7Days,
      },
      {
        label: 'Last 30 days',
        value: DateRangeInterval.Last30Days,
      },
      {
        label: 'Last 90 days',
        value: DateRangeInterval.Last90Days,
      },
    ],
  },
  {
    label: 'Year',
    options: [
      {
        label: 'Last 12 months',
        value: DateRangeInterval.Last12Months,
      },
      {
        label: 'This year',
        value: DateRangeInterval.ThisYear,
      },
      {
        label: 'Last year',
        value: DateRangeInterval.LastYear,
      },
    ],
  },
  {
    label: 'Custom',
    options: [
      {
        label: 'Custom range',
        value: DateRangeInterval.CustomRange,
      },
    ],
  },
];
