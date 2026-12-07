FROM node:20-alpine

WORKDIR /app

COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund && npm cache clean --force && rm -rf /root/.npm

COPY frontend/app ./app
COPY frontend/components ./components
COPY frontend/lib ./lib
COPY frontend/public ./public
COPY frontend/next.config.ts frontend/tsconfig.json frontend/tailwind.config.ts frontend/postcss.config.mjs frontend/eslint.config.mjs frontend/next-env.d.ts ./

ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG NEXT_PUBLIC_USE_MOCK=false
ARG NEXT_PUBLIC_AGENT_ESCROW_ADDRESS=0x0000000000000000000000000000000000000000

ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}
ENV NEXT_PUBLIC_USE_MOCK=${NEXT_PUBLIC_USE_MOCK}
ENV NEXT_PUBLIC_AGENT_ESCROW_ADDRESS=${NEXT_PUBLIC_AGENT_ESCROW_ADDRESS}
ENV NEXT_TELEMETRY_DISABLED=1

RUN npm run build

EXPOSE 3000
CMD ["npm", "run", "start"]
