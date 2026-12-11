import {render, screen} from '@testing-library/react';
import {userEvent} from '@testing-library/user-event';

import {Day, IssueFilterMode, IssueType} from '@/interfaces/Submission';
import {useStore} from '@/states/store';

import {ReportSummary} from './ReportSummary';

jest.mock('@/hooks', () => ({
  useSubmissionsQuery: () => ({isLoading: false}),
}));

jest.mock('@/utils', () => ({trackUmamiEvent: jest.fn()}));

beforeEach(() => {
  useStore.getState().setFilters();
});

test('removes Sunday without changing the selected issue filters or match mode', async () => {
  useStore.getState().setFilters({
    day: Day.Sunday,
    issues: [IssueType.Full, IssueType.Damaged],
    issueFilterMode: IssueFilterMode.Exclude,
  });
  render(<ReportSummary />);

  const user = userEvent.setup();
  await user.click(screen.getByRole('button', {name: 'Remove filter: Sunday'}));

  expect(useStore.getState().filters).toMatchObject({
    day: null,
    issues: [IssueType.Full, IssueType.Damaged],
    issueFilterMode: IssueFilterMode.Exclude,
  });
  expect(screen.getByRole('status')).toHaveFocus();
  await user.click(
    screen.getByRole('button', {name: 'Remove filter: Exclude: Parking full'})
  );
  expect(useStore.getState().filters).toMatchObject({
    issues: [IssueType.Damaged],
    issueFilterMode: IssueFilterMode.Exclude,
  });
});
