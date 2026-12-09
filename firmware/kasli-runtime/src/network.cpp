// SPDX-License-Identifier: MIT
#include "runtime.h"
#include <cstring>
extern "C" {
#include "lwip/init.h"
#include "lwip/netif.h"
#include "lwip/etharp.h"
#include "lwip/udp.h"
#include "lwip/tcp.h"
#include "lwip/timeouts.h"
#include "netif/ethernet.h"
}
namespace sinara::kasli {
static netif interface;
static udp_pcb *udp;
static Runtime *owner;
static uint32_t rx_sequence;
static err_t transmit(netif *, pbuf *p) {
  uint8_t frame[1536];
  if (p->tot_len > sizeof(frame)) return ERR_BUF;
  pbuf_copy_partial(p, frame, p->tot_len, 0);
  return platform_transmit(frame, p->tot_len) ? ERR_OK : ERR_MEM;
}
static err_t init(netif *n) {
  n->name[0] = 's'; n->name[1] = 'c'; n->output = etharp_output;
  n->linkoutput = transmit; n->mtu = 1500; n->hwaddr_len = 6;
  // Local simulation/development address; hardware deployment must supply identity.
  const uint8_t mac[6] = {2, 0x53, 0x43, 0, 0, 1};
  memcpy(n->hwaddr, mac, 6);
  n->flags = NETIF_FLAG_BROADCAST | NETIF_FLAG_ETHARP;
  return ERR_OK;
}
static void receive(void *, udp_pcb *, pbuf *p, const ip_addr_t *ip, u16_t port) {
  // Deliberately read-only diagnostics. Never expose a raw remote MMIO service.
  char request[4];
  if (p->tot_len == 4 && pbuf_copy_partial(p, request, 4, 0) == 4 &&
      memcmp(request, "STAT", 4) == 0)
    owner->submit({++rx_sequence, ip4_addr_get_u32(ip_2_ip4(ip)), port});
  pbuf_free(p);
}
static err_t tcp_receive(void *, tcp_pcb *pcb, pbuf *p, err_t err) {
  if (!p) return tcp_close(pcb);
  if (err != ERR_OK) return err;
  // Bounded raw-API echo. lwIP retains p and retries on ERR_MEM.
  if (p->tot_len > tcp_sndbuf(pcb)) return ERR_MEM;
  uint8_t bytes[2 * TCP_MSS];
  if (p->tot_len > sizeof(bytes)) { tcp_abort(pcb); pbuf_free(p); return ERR_ABRT; }
  pbuf_copy_partial(p, bytes, p->tot_len, 0);
  err = tcp_write(pcb, bytes, p->tot_len, TCP_WRITE_FLAG_COPY);
  if (err != ERR_OK) return err;
  tcp_recved(pcb, p->tot_len); pbuf_free(p); return ERR_OK;
}
static err_t accept(void *, tcp_pcb *pcb, err_t err) {
  if (err == ERR_OK) tcp_recv(pcb, tcp_receive);
  return err;
}
void network_start(Runtime &runtime) {
  owner = &runtime; lwip_init();
  ip4_addr_t ip, mask, gateway;
  IP4_ADDR(&ip, 192, 0, 2, 2); IP4_ADDR(&mask, 255, 255, 255, 0); IP4_ADDR(&gateway, 0, 0, 0, 0);
  if (!netif_add(&interface, &ip, &mask, &gateway, nullptr, init, ethernet_input))
    platform_panic("netif allocation");
  netif_set_default(&interface); netif_set_up(&interface); netif_set_link_up(&interface);
  udp = udp_new();
  if (!udp || udp_bind(udp, IP_ADDR_ANY, 6053) != ERR_OK) platform_panic("UDP bind");
  udp_recv(udp, receive, nullptr);
  auto *tcp = tcp_new();
  if (!tcp || tcp_bind(tcp, IP_ADDR_ANY, 6054) != ERR_OK) platform_panic("TCP bind");
  tcp = tcp_listen(tcp); if (!tcp) platform_panic("TCP listen");
  tcp_accept(tcp, accept);
}
void network_poll(Metrics &metrics) {
  uint8_t bytes[1536]; const int n = platform_receive(bytes, sizeof(bytes));
  if (n > 0) {
    ++metrics.network_rx;
    auto *p = pbuf_alloc(PBUF_RAW, n, PBUF_POOL);
    if (!p) ++metrics.network_drops;
    else {
      pbuf_take(p, bytes, n);
      if (interface.input(p, &interface) != ERR_OK) { pbuf_free(p); ++metrics.network_drops; }
    }
  } else if (n < 0) ++metrics.network_drops;
  sys_check_timeouts();
}
void network_results(Runtime &runtime, Metrics &metrics) {
  Result result;
  if (!runtime.result(result)) return;
  char text[128];
  const int n = snprintf(text, sizeof(text), "seq=%lu ok=%u status=%08lx loops=%lu max_us=%llu drops=%u\n",
    (unsigned long)result.request.sequence, result.ok, (unsigned long)result.status,
    (unsigned long)metrics.loops, (unsigned long long)metrics.max_step_us, runtime.requests().drops);
  if (n < 0 || size_t(n) >= sizeof(text)) { ++metrics.network_drops; return; }
  auto *p = pbuf_alloc(PBUF_TRANSPORT, n, PBUF_RAM);
  if (!p) { ++metrics.network_drops; return; }
  pbuf_take(p, text, n); ip_addr_t ip;
  ip_addr_set_ip4_u32(&ip, result.request.ip);
  if (udp_sendto(udp, p, &ip, result.request.port) == ERR_OK) ++metrics.network_tx;
  else ++metrics.network_drops;
  pbuf_free(p);
}
} // namespace sinara::kasli
extern "C" u32_t sys_now() { return platform_us() / 1000; }
