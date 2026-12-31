import {expect, test} from '@playwright/test';

import {
  IssueType,
  ParkingDuration,
  SubmissionApiPayload,
} from '../src/interfaces/Submission';
import {testDesktopViewport} from './constants';

test.use({viewport: testDesktopViewport, timezoneId: 'America/Toronto'});

const submissions: SubmissionApiPayload[] = [
  {
    id: 1,
    parking_time: '2025-02-24T17:00:00Z',
    issues: [IssueType.Full],
    parking_duration: ParkingDuration.Hours,
  },
  {
    id: 2,
    parking_time: '2025-03-08T17:00:00Z',
    issues: [IssueType.Full],
    parking_duration: ParkingDuration.Minutes,
  },
  {
    id: 3,
    parking_time: '2025-03-24T17:00:00Z',
    issues: [IssueType.Damaged],
    parking_duration: ParkingDuration.Minutes,
  },
  {
    id: 4,
    parking_time: '2025-04-02T17:00:00Z',
    issues: [IssueType.Abandoned],
    parking_duration: ParkingDuration.MultiDay,
  },
].map(submission => ({
  ...submission,
  latitude: 43.64,
  longitude: -79.38,
  comments: '',
  submitted_datetime: null,
  user: null,
}));

test.beforeEach(async ({context, page}) => {
  await context.route(/https?:\/\/(?!localhost|127\.0\.0\.1).+/, route =>
    route.abort()
  );
  await page.route(
    url => url.pathname === '/api/v2/submissions',
    async route => {
      const limit = Number(
        new URL(route.request().url()).searchParams.get('limit')
      );
      await route.fulfill({
        json: {
          pagination: {total_items: submissions.length},
          submissions: submissions.slice(0, limit),
        },
      });
    }
  );
  await page.goto('/dashboard?tab=filters');
  await expect(page.getByTestId('report-summary-count')).toHaveText('4', {
    timeout: 15_000,
  });
});

test('removes individual filters by keyboard and pointer', async ({page}) => {
  const summary = page.getByRole('region', {name: 'Report summary'});
  const count = summary.getByTestId('report-summary-count');
  const issue = page.getByRole('button', {name: 'Parking full', exact: true});
  const duration = page.getByRole('checkbox', {name: 'less than an hour'});

  await issue.click();
  await expect(count).toHaveText('2');
  await duration.check();
  await expect(count).toHaveText('1');
  await expect(summary.getByText('All dates', {exact: true})).toBeVisible();

  const removeIssue = summary.getByRole('button', {
    name: 'Remove filter: Parking full',
  });
  await removeIssue.focus();
  await removeIssue.press('Enter');
  await expect(summary.getByRole('status')).toBeFocused();
  await expect(issue).toHaveAttribute('aria-pressed', 'false');
  await expect(duration).toBeChecked();
  await expect(count).toHaveText('2');

  await summary
    .getByRole('button', {name: 'Remove filter: less than an hour'})
    .click();
  await expect(duration).not.toBeChecked();
  await expect(count).toHaveText('4');
  await expect(summary.getByRole('list', {name: 'Active filters'})).toHaveCount(
    0
  );

  const shortTerm = page.getByRole('button', {name: 'Short-Term'});
  await shortTerm.click();
  await expect(count).toHaveText('3');
  await summary
    .getByRole('button', {name: 'Remove filter: less than an hour'})
    .click();
  await expect(count).toHaveText('1');
  await shortTerm.click();
  await expect(count).toHaveText('3');
});

test('shows the selected bounds and keeps a date filter removable with zero results', async ({
  page,
}) => {
  const summary = page.getByRole('region', {name: 'Report summary'});
  const select = page.getByLabel('Select:', {exact: true});
  await select.selectOption('custom_range');
  const startDate = page.getByLabel('Start date:');
  await startDate.fill('2025-03-01');
  await page.getByLabel('End date:').fill('2025-03-31');
  await page.getByRole('button', {name: 'Apply', exact: true}).click();

  const removeDate = summary.getByRole('button', {
    name: 'Remove filter: March 1, 2025 - March 31, 2025',
  });
  await expect(removeDate).toBeVisible();
  await expect(summary.getByTestId('report-summary-count')).toHaveText('2');

  const abandoned = page.getByRole('button', {
    name: 'Abandoned bicycle',
    exact: true,
  });
  await abandoned.click();
  await expect(summary.getByRole('status')).toHaveText(
    'No reports match filter criteria'
  );
  await removeDate.click();
  await expect(summary.getByText('All dates', {exact: true})).toBeVisible();
  await expect(select).toHaveValue('all_dates');
  await expect(startDate).toHaveCount(0);
  await expect(abandoned).toHaveAttribute('aria-pressed', 'true');
  await expect(summary.getByTestId('report-summary-count')).toHaveText('1');
});
