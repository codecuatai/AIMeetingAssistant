# Build Next.js theo nhiều giai đoạn và chạy bản production trong image gọn hơn.
FROM node:22-alpine AS build

WORKDIR /app

RUN corepack enable

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/package.json
COPY packages/contracts/package.json packages/contracts/package.json
RUN pnpm install --frozen-lockfile

COPY apps/web apps/web
COPY packages/contracts packages/contracts

ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL}
ARG NEXT_PUBLIC_ENABLE_LLM_FEATURES=true
ENV NEXT_PUBLIC_ENABLE_LLM_FEATURES=${NEXT_PUBLIC_ENABLE_LLM_FEATURES}
ARG NEXT_PUBLIC_DIARIZATION_PROVIDER=energy
ENV NEXT_PUBLIC_DIARIZATION_PROVIDER=${NEXT_PUBLIC_DIARIZATION_PROVIDER}

RUN pnpm --filter @ai-meeting/web build

FROM node:22-alpine AS runtime

WORKDIR /app
ENV NODE_ENV=production

RUN corepack enable

COPY --from=build /app/package.json /app/pnpm-lock.yaml /app/pnpm-workspace.yaml ./
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/apps/web/package.json ./apps/web/package.json
COPY --from=build /app/apps/web/node_modules ./apps/web/node_modules
COPY --from=build /app/apps/web/.next ./apps/web/.next
COPY --from=build /app/packages/contracts ./packages/contracts

USER node

EXPOSE 3000

CMD ["pnpm", "--filter", "@ai-meeting/web", "start"]
