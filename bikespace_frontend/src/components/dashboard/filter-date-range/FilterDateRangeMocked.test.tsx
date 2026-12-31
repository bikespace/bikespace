import {render, screen} from '@testing-library/react';
import {userEvent} from '@testing-library/user-event';
import {DateRangeInterval} from '@/interfaces/Submission';
import {FilterDateRange} from './FilterDateRange';

// Mock today's date without needing to manually advance timings
const todayDate = new Date('2024-12-31T00:00:00');
const endDateValue = new Date('2024-12-31T23:59:59.999');
jest.useFakeTimers({advanceTimers: true}).setSystemTime(todayDate);

const mockTrackUmamiEvent = jest.fn().mockName('mockTrackUmamiEvent');
jest.mock('@/utils', () => ({
  trackUmamiEvent: (...args: Parameters<typeof mockTrackUmamiEvent>) =>
    mockTrackUmamiEvent(...args),
}));

const mockSetFilters = jest.fn().mockName('mockSetFilters');
jest.mock('@/states/store', () => ({
  useStore: () => ({
    dateRange: {from: null, to: null},
    setFilters: mockSetFilters,
  }),
}));

const dateFilterInputs = {
  [DateRangeInterval.Last7Days]: {
    dateRange: {
      from: new Date('2024-12-25T00:00:00'),
      to: endDateValue,
    },
    dateRangeInterval: DateRangeInterval.Last7Days,
  },
  [DateRangeInterval.Last30Days]: {
    dateRange: {
      from: new Date('2024-12-02T00:00:00'),
      to: endDateValue,
    },
    dateRangeInterval: DateRangeInterval.Last30Days,
  },
  [DateRangeInterval.Last90Days]: {
    dateRange: {
      from: new Date('2024-10-03T00:00:00'),
      to: endDateValue,
    },
    dateRangeInterval: DateRangeInterval.Last90Days,
  },
  [DateRangeInterval.Last12Months]: {
    dateRange: {
      from: new Date('2024-01-01T00:00:00'),
      to: endDateValue,
    },
    dateRangeInterval: DateRangeInterval.Last12Months,
  },
  [DateRangeInterval.ThisYear]: {
    dateRange: {
      from: new Date('2024-01-01T00:00:00'),
      to: endDateValue,
    },
    dateRangeInterval: DateRangeInterval.ThisYear,
  },
  [DateRangeInterval.LastYear]: {
    dateRange: {
      from: new Date('2023-01-01T00:00:00'),
      to: new Date('2023-12-31T23:59:59.999'),
    },
    dateRangeInterval: DateRangeInterval.LastYear,
  },
};

describe('FilterDateRangeMocked', () => {
  beforeEach(() => {
    render(<FilterDateRange />);
  });

  test.each(Object.entries(dateFilterInputs))(
    'should set correct date range for %s option',
    async (interval, calledWith) => {
      const user = userEvent.setup();
      const dateFilterSelect = screen.getByRole('combobox');

      await user.selectOptions(dateFilterSelect, interval);
      expect(mockSetFilters).toHaveBeenLastCalledWith(calledWith);
      expect(mockTrackUmamiEvent).toHaveBeenCalled();
      mockTrackUmamiEvent.mockClear();
    }
  );
});
