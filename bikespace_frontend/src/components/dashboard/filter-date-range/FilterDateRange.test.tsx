import {render, screen} from '@testing-library/react';
import {userEvent} from '@testing-library/user-event';
import {DateRangeInterval} from '@/interfaces/Submission';
import {FilterDateRange} from './FilterDateRange';

describe('FilterDateRange', () => {
  beforeEach(() => {
    render(<FilterDateRange />);
  });

  test('should render a select control with all the DateRangeInterval options', () => {
    const dateFilterSelect = screen.getByRole('combobox');
    expect(dateFilterSelect.tagName).toMatch(/select/i);
    expect(dateFilterSelect.getAttribute('name')).toEqual('dateRange');

    const dateFilterOptions = screen.getAllByRole('option');
    expect(dateFilterOptions.map(opt => opt.getAttribute('value'))).toEqual(
      expect.arrayContaining(Object.values(DateRangeInterval))
    );
  });

  test('custom date input appears when Custom Range selected', async () => {
    const user = userEvent.setup();
    const dateFilterSelect = screen.getByRole('combobox');

    expect(screen.queryByTestId('FilterDateRangeCustom')).toBeNull();
    await user.selectOptions(dateFilterSelect, DateRangeInterval.CustomRange);
    expect(screen.getByTestId('FilterDateRangeCustom')).toBeInTheDocument();
  });
});
