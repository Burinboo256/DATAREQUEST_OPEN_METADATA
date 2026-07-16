import { lazy, Suspense } from "react";
import { Navigate, createBrowserRouter, createMemoryRouter } from "react-router-dom";

import { AuthGuard, PermissionGuard } from "@/features/auth/auth-guard";
import { DashboardPage } from "@/pages/dashboard-page";
import { ApprovalDetailPage } from "@/pages/approval-detail-page";
import { AdminSettingsPage } from "@/pages/admin-settings-page";
import { ApprovalInboxPage } from "@/pages/approval-inbox-page";
import { CatalogDetailPage } from "@/pages/catalog-detail-page";
import { CatalogPage } from "@/pages/catalog-page";
import { EmptySectionPage } from "@/pages/empty-section-page";
import { LoginPage } from "@/pages/login-page";
import {
  ConfirmEmailPage,
  ForgotPasswordPage,
  RegisterPage,
  ResetPasswordPage,
} from "@/pages/local-auth-pages";
import { RequestDetailPage } from "@/pages/request-detail-page";
import { RequestListPage } from "@/pages/request-list-page";
import { RequestWizardPage } from "@/pages/request-wizard-page";
import { NotificationsPage } from "@/pages/notifications-page";
import { GovernanceDashboardPage } from "@/pages/governance-dashboard-page";
import { IssueCreatePage } from "@/pages/issue-create-page";
import { IssueDetailPage } from "@/pages/issue-detail-page";
import { IssueListPage } from "@/pages/issue-list-page";
import { MetadataGapsPage } from "@/pages/metadata-gaps-page";
import { ProvisioningDetailPage } from "@/pages/provisioning-detail-page";
import { ProvisioningListPage } from "@/pages/provisioning-list-page";

const PolicyManagementPage = lazy(() =>
  import("@/pages/policy-management-page").then((module) => ({
    default: module.PolicyManagementPage,
  })),
);

const routes = [
  { path: "/login", element: <LoginPage /> },
  { path: "/register", element: <RegisterPage /> },
  { path: "/confirm-email", element: <ConfirmEmailPage /> },
  { path: "/forgot-password", element: <ForgotPasswordPage /> },
  { path: "/reset-password", element: <ResetPasswordPage /> },
  {
    path: "/",
    element: <AuthGuard />,
    children: [
      { index: true, element: <Navigate to="/dashboard" replace /> },
      { path: "dashboard", element: <DashboardPage /> },
      {
        path: "catalog",
        element: (
          <PermissionGuard permission="catalog:read">
            <CatalogPage />
          </PermissionGuard>
        ),
      },
      {
        path: "catalog/:entityType/:entityId",
        element: (
          <PermissionGuard permission="catalog:read">
            <CatalogDetailPage />
          </PermissionGuard>
        ),
      },
      { path: "requests", element: <RequestListPage /> },
      {
        path: "requests/new",
        element: (
          <PermissionGuard permission="requests:create">
            <RequestWizardPage />
          </PermissionGuard>
        ),
      },
      { path: "requests/:requestId", element: <RequestDetailPage /> },
      {
        path: "requests/:requestId/issue",
        element: (
          <PermissionGuard permission="issues:report">
            <IssueCreatePage />
          </PermissionGuard>
        ),
      },
      {
        path: "requests/:requestId/edit",
        element: (
          <PermissionGuard permission="requests:create">
            <RequestWizardPage />
          </PermissionGuard>
        ),
      },
      {
        path: "approvals",
        element: (
          <PermissionGuard permission="requests:review">
            <ApprovalInboxPage />
          </PermissionGuard>
        ),
      },
      {
        path: "approvals/:approvalId",
        element: (
          <PermissionGuard permission="requests:review">
            <ApprovalDetailPage />
          </PermissionGuard>
        ),
      },
      {
        path: "provisioning",
        element: (
          <PermissionGuard permission="provisioning:manage">
            <ProvisioningListPage />
          </PermissionGuard>
        ),
      },
      {
        path: "provisioning/:taskId",
        element: (
          <PermissionGuard permission="provisioning:manage">
            <ProvisioningDetailPage />
          </PermissionGuard>
        ),
      },
      { path: "issues", element: <IssueListPage /> },
      {
        path: "steward/dashboard",
        element: (
          <PermissionGuard permission="governance:read">
            <GovernanceDashboardPage />
          </PermissionGuard>
        ),
      },
      {
        path: "steward/issues",
        element: (
          <PermissionGuard permission="issues:manage">
            <IssueListPage />
          </PermissionGuard>
        ),
      },
      { path: "steward/issues/:issueId", element: <IssueDetailPage /> },
      {
        path: "steward/metadata-gaps",
        element: (
          <PermissionGuard permission="issues:manage">
            <MetadataGapsPage />
          </PermissionGuard>
        ),
      },
      {
        path: "governance",
        element: (
          <PermissionGuard permission="governance:read">
            <GovernanceDashboardPage />
          </PermissionGuard>
        ),
      },
      {
        path: "admin/settings",
        element: (
          <PermissionGuard permission="admin:manage">
            <AdminSettingsPage />
          </PermissionGuard>
        ),
      },
      {
        path: "admin/policies",
        element: (
          <PermissionGuard permission="policy:read">
            <Suspense fallback={<p className="text-sm text-slate-500">กำลังโหลด Policy Management</p>}>
              <PolicyManagementPage />
            </Suspense>
          </PermissionGuard>
        ),
      },
      { path: "notifications", element: <NotificationsPage /> },
      { path: "profile", element: <EmptySectionPage /> },
    ],
  },
];

export const router = createBrowserRouter(routes);
export const createTestRouter = (entries: string[]) => createMemoryRouter(routes, { initialEntries: entries });
